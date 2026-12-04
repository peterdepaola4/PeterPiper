"""
4.4 "Teach PeterPiper this kind of movie": what you did on one movie, kept under
a name, to do the same again on another movie of the same kind.

A taught kind is a saved-settings file (presets.py: the whole analysis Settings -
tracking rules by channel NAME, detection, size limits, background, checks,
baseline, export list, graph look) with one more part, "teach":

  "channels"       the channel names of the movie it was taught on
  "needs"          the channel names its rules use (main + helper channels) - a
                   movie FITS when it has every one of them (never a file name)
  "comps"          the compartments that are followed (and so measured)
  "detector"       the name of your trained auto-detect (detectors.py) to pick the
                   cells with, or "" for the standard AUTO-DETECT
  "outline_steps"  the outline you chose after AUTO-DETECT: 0 as found, -2 tighter,
                   +2 wider (the 'Resize all cells together' notches), or null
  "background"     how the background was chosen ("proposed", "hand" ...)
  "cells"          how many cells were followed / left out when it was taught

One file per kind in the user's profile ('Taught movies'), written in one step
(the old file or the new one, never half of it). A file that cannot be read is
skipped. Nothing here is ever applied by itself: apply() is called only when the
user picks a kind ("Do it like ..."), and it gives exactly the Settings that
loading the same file as saved settings gives (presets.analysis_settings).

No Qt in this module.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Sequence

from . import presets as PR
from .config import Settings

PART = "teach"
FOLDER = "Taught movies"
PLURAL = {"nucleus": "nuclei", "cell": "whole cells", "cytoplasm": "cytoplasm",
          "mito": "mitochondria"}


# ======================================================================
#  A taught kind
# ======================================================================
@dataclass
class Kind:
    name: str
    path: Path
    blob: dict = field(default_factory=dict)       # the whole file

    @property
    def part(self) -> dict:
        p = self.blob.get(PART)
        return p if isinstance(p, dict) else {}

    @property
    def rules(self) -> List[dict]:
        a = self.blob.get("analysis")
        r = a.get("track_rules") if isinstance(a, dict) else None
        return [d for d in (r or []) if isinstance(d, dict)]

    @property
    def needs(self) -> List[str]:
        got = self.part.get("needs")
        if isinstance(got, list) and got:
            return [str(c) for c in got]
        return needed_channels(self.rules)

    @property
    def detector(self) -> str:
        return str(self.part.get("detector") or "")

    @property
    def outline_steps(self) -> Optional[int]:
        v = self.part.get("outline_steps")
        return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None

    def fits(self, channels: Sequence[str]) -> bool:
        """True if a movie with these channel names has every channel it needs."""
        have = {str(c) for c in channels}
        return bool(self.needs) and all(c in have for c in self.needs)

    def why_not(self, channels: Sequence[str]) -> str:
        """'' when it fits, else why not, in plain words (the hover of a greyed kind)."""
        have = [str(c) for c in channels]
        if not self.needs:
            return "This one holds no channel to follow."
        gone = [c for c in self.needs if c not in have]
        if not gone:
            return ""
        return (f"Needs the channel{'s' if len(gone) > 1 else ''} {_and(gone)} - this movie "
                f"has {_and(have) or 'no channels'}.")

    def describe(self) -> str:
        """One plain line: 'Follows Green nuclei, uses Red to find them, leaves out
        dim cells'."""
        return describe(self.rules, self.part, _limits_of(self.detector))


def _and(words: Sequence[str]) -> str:
    w = [str(x) for x in words if str(x)]
    return w[0] if len(w) == 1 else ", ".join(w[:-1]) + " and " + w[-1] if w else ""


def needed_channels(rules: Sequence[dict]) -> List[str]:
    """The channel names these rules (TrackRule.to_dict) use, main channels first."""
    out: List[str] = []
    for d in rules:
        for v in [d.get("a")] + list(d.get("helpers") or []) + [d.get("b")]:
            if isinstance(v, str) and v.strip() and v not in out:
                out.append(v)
    return out


def default_name(rules: Sequence[dict]) -> str:
    """'Green + Red': the channels the rules use."""
    return " + ".join(needed_channels(rules)) or "My movies"


def _limits_of(detector: str) -> Optional[dict]:
    if not detector:
        return None
    try:
        from . import detectors as DT
        for d in DT.listing():
            if d.name == detector:
                return dict(d.limits or {})
    except Exception:                                              # noqa: BLE001
        pass
    return None


def _left_out(rules: Sequence[dict], limits: Optional[dict]) -> str:
    """What is left out by itself, in a few words ('' = nothing)."""
    if limits:
        bits = []
        if any(float(v or 0) > 0 for k in ("snr", "rel")
               for v in (limits.get(k) or {}).values()):
            bits.append("dim cells")
        if float(limits.get("area_min", 0) or 0) > 0:
            bits.append("small ones")
        if float(limits.get("area_max", 3000) or 3000) < 3000:
            bits.append("big ones")
        if float(limits.get("circ_min", 0) or 0) > 0:
            bits.append("odd shapes")
        if bits:
            return _and(bits)
    helpers = [h for d in rules for h in (d.get("helpers") or []) if isinstance(h, str)]
    seconds = [d.get("b") for d in rules if d.get("mode") == "if" and d.get("b")]
    if helpers or seconds:
        return "cells without " + _and(list(dict.fromkeys(helpers + seconds)))
    return ""


def describe(rules: Sequence[dict], part: Optional[dict] = None,
             limits: Optional[dict] = None, left_out: bool = True) -> str:
    follows, uses = [], []
    for d in rules:
        what = PLURAL.get(str(d.get("comp")), str(d.get("comp")))
        follows.append(f"{d.get('a')} {what}")
        hs = [h for h in (d.get("helpers") or []) if isinstance(h, str)]
        if d.get("mode") in ("with", "and", "if") and d.get("b"):
            hs.append(str(d.get("b")))
        uses += [h for h in hs if h not in uses]
    if not follows:
        return "Nothing to follow"
    txt = "Follows " + _and(follows)
    if uses:
        txt += f", uses {_and(uses)} to find them"
    out = _left_out(rules, limits) if left_out else ""
    if out:
        txt += f", leaves out {out}"
    return txt


def outline_words(steps: Optional[int]) -> str:
    if steps is None:
        return "as you set it by hand (not remembered)"
    if steps == 0:
        return "as found"
    return f"a little {'wider' if steps > 0 else 'tighter'}"


def summary(rules: Sequence[dict], detector: str = "", outline_steps: Optional[int] = 0,
            background: str = "", settings: Optional[Settings] = None,
            n_cells: int = 0, n_out: int = 0) -> List[str]:
    """What will be remembered: at most 5 short lines (the Teach window)."""
    limits = _limits_of(detector)
    lines = [describe(rules, None, None, left_out=False) + "."]
    lines.append("Picks cells " + (f"like your '{detector}'" if detector else
                                   "the standard way (AUTO-DETECT)")
                 + (f", leaves out {_left_out(rules, limits)}" if _left_out(rules, limits)
                    else "") + ".")
    bg = {"proposed": "one of the proposed squares", "hand": "drawn by hand",
          "click": "placed by hand", "auto": "placed automatically"}.get(background, "")
    lines.append(f"Outline: {outline_words(outline_steps)}."
                 + (f" Background: {bg}." if bg else ""))
    if settings is not None:
        lines.append(f"Baseline: timepoint {int(settings.baseline_timepoint)}. Cells may move "
                     f"{float(settings.max_move_um):g} µm and change size by "
                     f"{round(100 * float(settings.track_size_tol)):g} % per timepoint.")
    lines.append("Also: the graph look and your export list."
                 + (f" (Taught on {n_cells} cells, {n_out} left out.)" if n_cells else ""))
    return lines[:5]


# ======================================================================
#  Files
# ======================================================================
def folder() -> Path:
    """<your profile>/Taught movies - one .json per taught kind."""
    from .config import _settings_file
    d = _settings_file().parent / FOLDER
    d.mkdir(parents=True, exist_ok=True)
    return d


def safe_name(name: str) -> str:
    keep = "".join(ch if ch.isalnum() or ch in " -_()+" else "-" for ch in str(name)).strip()
    return keep[:60].rstrip(" .") or "My movies"


def _path(name: str) -> Path:
    return folder() / f"{safe_name(name)}.json"


def make(name: str, settings: Settings, channels: Sequence[str], detector: str = "",
         outline_steps: Optional[int] = 0, background: str = "", n_cells: int = 0,
         n_out: int = 0, plot: Optional[dict] = None) -> dict:
    """The file's contents: presets.make_blob (the Settings, as every saved-settings
    file) + the "teach" part."""
    blob = PR.make_blob(str(name).strip(), settings, plot)
    rules = [d for d in (blob["analysis"].get("track_rules") or []) if isinstance(d, dict)]
    blob[PART] = {"channels": [str(c) for c in channels],
                  "needs": needed_channels(rules),
                  "comps": [str(d.get("comp")) for d in rules],
                  "detector": str(detector or ""),
                  "outline_steps": None if outline_steps is None else int(outline_steps),
                  "background": str(background or ""),
                  "cells": {"found": int(n_cells), "left_out": int(n_out)}}
    return blob


def save(name: str, settings: Settings, channels: Sequence[str], **more) -> Kind:
    """Teach (or teach again: the same name is replaced). One step on disk: the file
    is fully the old or fully the new one."""
    name = str(name).strip()
    if not name:
        raise ValueError("Give it a name first.")
    from .safety import replace_own_file
    blob = make(name, settings, channels, **more)
    p = _path(name)
    with replace_own_file(p) as stream:
        stream.write(json.dumps(blob, indent=1).encode("utf-8"))
    return Kind(name, p, blob)


def _read(p: Path) -> Optional[Kind]:
    """The kind in this file, or None (damaged, not a taught kind): never raises."""
    try:
        blob = PR.read(p)
    except (ValueError, OSError):
        return None
    try:
        if not isinstance(blob.get(PART), dict) or not isinstance(blob.get("analysis"), dict):
            return None
        return Kind(str(blob.get("name") or p.stem), p, blob)
    except Exception:                                              # noqa: BLE001
        return None


def listing(channels: Optional[Sequence[str]] = None) -> List[Kind]:
    """Your taught kinds: those that fit these channel names first (all of them when
    no channels are given), each group by name. Damaged files are left out."""
    try:
        files = sorted(folder().glob("*.json"))
    except OSError:
        return []
    kinds = [k for k in (_read(p) for p in files) if k is not None]
    kinds.sort(key=lambda k: k.name.lower())
    if channels is None:
        return kinds
    return [k for k in kinds if k.fits(channels)] + [k for k in kinds if not k.fits(channels)]


def find(name: str) -> Optional[Kind]:
    p = _path(name)
    k = _read(p) if p.exists() else None
    if k is not None:
        return k
    return next((k for k in listing() if k.name == str(name).strip()), None)


def delete(name: str) -> bool:
    k = find(name)
    if k is None:
        return False
    try:
        k.path.unlink()
    except OSError:
        return False
    return True


def rename(old: str, new: str) -> Kind:
    """The kind under another name (FileExistsError if that name is taken)."""
    new = str(new).strip()
    k = find(old)
    if k is None:
        raise ValueError(f"'{old}' was not found.")
    if not new:
        raise ValueError("Give it a name first.")
    p = _path(new)
    if p.exists() and p.resolve() != k.path.resolve():
        raise FileExistsError(str(p))
    from .safety import replace_own_file
    blob = dict(k.blob)
    blob["name"] = new
    with replace_own_file(p) as stream:
        stream.write(json.dumps(blob, indent=1).encode("utf-8"))
    if p.resolve() != k.path.resolve():
        try:
            k.path.unlink()
        except OSError:
            pass
    return Kind(new, p, blob)


# ======================================================================
#  Applying one (only ever when the user picks it)
# ======================================================================
@dataclass
class Applied:
    settings: Settings                    # = presets.analysis_settings(file, base)
    rules: list                           # rules.TrackRule, for this movie's channels
    detector: object = None               # detectors.Detector, or None
    outline_steps: Optional[int] = None
    missing: List[str] = field(default_factory=list)   # what could not be applied
    said: str = ""                        # one line: what was set


def apply(kind: Kind, base: Optional[Settings], channels: Sequence[str]) -> Applied:
    """The Settings / rules / trained auto-detect of a taught kind for a movie with
    these channel names, and a plain list of what could not be applied."""
    from .rules import TrackRule
    names = [str(c) for c in channels]
    s = PR.analysis_settings(kind.blob, base)
    if s is None:
        raise ValueError(f"'{kind.name}' holds no analysis settings.")
    rules, missing = [], []
    for d in kind.rules:
        r = TrackRule.from_dict(d, names)
        what = f"{d.get('a')} {PLURAL.get(str(d.get('comp')), str(d.get('comp')))}"
        if r is None:
            gone = [c for c in needed_channels([d]) if c not in names]
            missing.append(f"Following {what}: this movie has no channel "
                           f"{_and(gone) or d.get('a')}.")
        elif r.comp not in {q.comp for q in rules}:
            rules.append(r)
    det = None
    if kind.detector:
        try:
            from . import detectors as DT
            det = next((d for d in DT.listing() if d.name == kind.detector), None)
        except Exception:                                          # noqa: BLE001
            det = None
        if det is None:
            missing.append(f"Your trained auto-detect '{kind.detector}' is not on this "
                           f"computer - the standard AUTO-DETECT is used.")
        elif not det.fits(names):
            missing.append(f"Your trained auto-detect '{kind.detector}' needs the channels "
                           f"{_and(det.channels())} - the standard AUTO-DETECT is used.")
            det = None
    said = f"Set like '{kind.name}': " + kind.describe()[:1].lower() + kind.describe()[1:] + "."
    if kind.outline_steps is not None:             # (the quick mode applies it by itself)
        said += f" In the quick mode: outline {outline_words(kind.outline_steps)}."
    if missing:
        said += " Not set: " + " ".join(missing)
    return Applied(s, rules, det, kind.outline_steps, missing, said)
