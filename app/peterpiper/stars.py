"""
PeterPiper 4.4: starred graphs - the graphs you liked in the Compare window, kept so
you can find them again, open them, or send them to Prism later.

A star is a SNAPSHOT: the graph's view AND the movies it was made from. Kept per
user, next to the settings (history.home_dir()):

    stars.json          {"version": 1, "stars": [star, ...]}   (oldest first)
    stars/<id>.png      a small picture of each starred graph

    star = {"id": "3f2a...", "name": "F/F0 GFP vs time", "when": "2026-12-04T10:15:00",
            "page": "builder" | "averages",
            "title": the graph's sentence / title when it was starred,
            "view": builder page:  {"spec": GraphSpec.to_dict(), "line": "movie" | ...,
                                    "mode": the averages page's 'Show' choice}
                    averages page: CompareWindow.plot_settings() (what is plotted
                                   against what, error, baseline, title, graph ...)
            "movies": [{"path": run file, "key": the movie's key (CompareWindow.run_key),
                        "label": its name in the graph, "group": its experiment,
                        "colour": its colour, "line": its cell line, "nd2": the movie's
                        file name}, ...]   one per ticked movie, in list order
            "group_colours": {experiment: colour},
            "same": a fingerprint of page + view + movies (identity())}

Rules of this file (the stars are the user's - never lost by a hiccup):
  * every write is a temporary file, then one os.replace (safety.replace_own_file);
  * a file that is there but cannot be READ just now (in use, no permission) is never
    written over - the change is refused with a plain sentence instead;
  * a damaged file (not JSON) is put aside as 'stars (damaged ...).json' before a new
    one is started - nothing is deleted;
  * nothing here raises into the window: add / rename / remove / set_picture return a
    plain sentence ('' = it worked), load() and get() return what could be read.

PeterPiper 4.5 (sub-experiments in the Compare window): a movie's 'group' is the
stored name of what it is in - a sub-experiment's is '<experiment> › <sub>', so opening
a star brings the nesting back. regroup({old: new}) makes the stars follow when such
a name changes (an experiment renamed, or moved into / out of another one).

No Qt here: a picture is PNG bytes made by the window.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Tuple

from .safety import error_text, long_path, replace_own_file

VERSION = 1
NAME_MAX = 80                    # a star's name: at most this many characters
PAGES = ("builder", "averages")
_LOCK = threading.RLock()


# ------------------------------------------------------------------- places
def folder() -> Path:
    from .history import home_dir
    return home_dir()


def stars_file() -> Path:
    return folder() / "stars.json"


def pictures_dir() -> Path:
    return folder() / "stars"


def picture_path(star_id: str) -> Path:
    """Where this star's small picture is kept (it may not be there)."""
    safe = "".join(ch for ch in str(star_id) if ch.isalnum() or ch in "-_") or "star"
    return pictures_dir() / f"{safe}.png"


def has_picture(star_id: str) -> bool:
    try:
        return os.path.isfile(long_path(picture_path(star_id)))
    except OSError:
        return False


# ------------------------------------------------------------- read / write
def _stars_of(d) -> List[dict]:
    items = d.get("stars") if isinstance(d, dict) else None
    out, seen = [], set()
    for s in items if isinstance(items, list) else []:
        if isinstance(s, dict) and s.get("id") and str(s["id"]) not in seen:
            seen.add(str(s["id"]))
            out.append(s)
    return out


def _aside(p: Path) -> None:
    """Put a damaged stars file aside under a name not used yet (OSError when that
    cannot be done - the caller then writes nothing)."""
    stamp = datetime.now().strftime("%Y-%m-%d %H-%M-%S")
    n = 1
    while True:
        tail = "" if n == 1 else f" {n}"
        dst = p.with_name(f"{p.stem} (damaged {stamp}{tail}){p.suffix}")
        if not os.path.exists(long_path(dst)):
            break
        n += 1
    os.replace(long_path(p), long_path(dst))


def _read(strict: bool = False) -> List[dict]:
    """The stars on disk ([] when there is no file). strict (before a write):
    OSError when the file is there but cannot be read now; a damaged file is put
    aside first. Not strict (just looking): what can be read, the file untouched."""
    p = stars_file()
    try:
        with open(long_path(p), "rb") as fh:
            raw = fh.read()
    except FileNotFoundError:
        return []
    except OSError:
        if strict:
            raise
        return []
    try:
        d = json.loads(raw.decode("utf-8"))
        if not isinstance(d, dict):
            raise ValueError("not a stars file")
    except ValueError:                      # (UnicodeDecodeError is a ValueError)
        if strict:
            _aside(p)
        return []
    return _stars_of(d)


def _write(stars: List[dict]) -> None:
    data = json.dumps({"version": VERSION, "stars": stars}, indent=1).encode("utf-8")
    with replace_own_file(stars_file()) as stream:
        stream.write(data)


def _why(exc: BaseException) -> str:
    return ("Your starred graphs could not be changed just now (" + error_text(exc) +
            "). Nothing was lost - try again in a moment.")


# -------------------------------------------------------------------- looking
def load() -> List[dict]:
    """Every star, oldest first. Never raises."""
    with _LOCK:
        try:
            return _read()
        except Exception:                                          # noqa: BLE001
            return []


def get(star_id: str) -> Optional[dict]:
    return next((s for s in load() if str(s.get("id")) == str(star_id)), None)


def count() -> int:
    return len(load())


# --------------------------------------------------------------------- making
def short_name(text: str, limit: int = NAME_MAX) -> str:
    """One line, at most `limit` characters (cut at a word, with '…')."""
    t = " ".join(str(text or "").split())
    if len(t) <= limit:
        return t
    cut = t[:limit - 1]
    sp = cut.rfind(" ")
    if sp >= limit // 2:
        cut = cut[:sp]
    return cut.rstrip(" ,;:-") + "…"


def identity(page: str, view, movies, group_colours=None) -> str:
    """A fingerprint of a view and its movies: two stars with the same one show the
    same graph of the same movies."""
    blob = json.dumps({"page": str(page), "view": view, "movies": movies,
                       "group_colours": group_colours or {}},
                      sort_keys=True, default=str)
    return hashlib.sha1(blob.encode("utf-8")).hexdigest()


def new_star(page: str, title: str, view: dict, movies: List[dict], name: str = "",
             group_colours: Optional[dict] = None) -> dict:
    """A star ready for add() (JSON only: the view and the movies are copied)."""
    page = page if page in PAGES else "builder"
    view = json.loads(json.dumps(view or {}, default=str))
    movies = json.loads(json.dumps(list(movies or []), default=str))
    gc = json.loads(json.dumps(dict(group_colours or {}), default=str))
    title = " ".join(str(title or "").split())
    return {"id": uuid.uuid4().hex[:12],
            "name": short_name(name or title) or "Starred graph",
            "when": datetime.now().isoformat(timespec="seconds"),
            "page": page, "title": title, "view": view, "movies": movies,
            "group_colours": gc, "same": identity(page, view, movies, gc)}


def find_same(star: dict, stars: Optional[List[dict]] = None) -> Optional[dict]:
    same = str(star.get("same") or "")
    if not same:
        return None
    for s in (load() if stars is None else stars):
        if str(s.get("same") or "") == same:
            return s
    return None


def _save_picture(star_id: str, png: Optional[bytes]) -> None:
    if not png:
        return
    with replace_own_file(picture_path(star_id)) as stream:
        stream.write(bytes(png))


def add(star: dict, picture: Optional[bytes] = None) -> Tuple[Optional[dict], bool, str]:
    """Keep this star. Returns (the star kept, new?, problem): a star with the same
    view and the same movies is not kept twice - the one there already comes back
    (new = False). problem: a plain sentence when it could not be kept (then the
    star is None and nothing on disk changed)."""
    with _LOCK:
        try:
            stars = _read(strict=True)
            old = find_same(star, stars)
            if old is not None:
                if picture and not has_picture(str(old["id"])):
                    try:
                        _save_picture(str(old["id"]), picture)
                    except (OSError, ValueError):
                        pass
                return old, False, ""
            stars.append(dict(star))
            _write(stars)
        except (OSError, ValueError) as e:
            return None, False, _why(e)
        try:                                 # the picture is an extra: a star without
            _save_picture(str(star["id"]), picture)    # one still opens
        except (OSError, ValueError):
            pass
        return dict(star), True, ""


def _change(star_id: str, change) -> str:
    with _LOCK:
        try:
            stars = _read(strict=True)
            i = next((i for i, s in enumerate(stars) if str(s.get("id")) == str(star_id)), None)
            if i is None:
                return "This starred graph is no longer there."
            change(stars, i)
            _write(stars)
        except (OSError, ValueError) as e:
            return _why(e)
        return ""


def rename(star_id: str, name: str) -> str:
    """'' when renamed, else why not (an empty name is refused)."""
    name = short_name(name)
    if not name:
        return "A starred graph needs a name."
    return _change(star_id, lambda stars, i: stars[i].__setitem__("name", name))


def remove(star_id: str) -> str:
    """Take this star (and its small picture) away - never any data. '' when done."""
    why = _change(star_id, lambda stars, i: stars.pop(i))
    if not why:
        try:
            os.remove(long_path(picture_path(star_id)))
        except OSError:
            pass
    return why


def regroup(names: dict) -> int:
    """4.5: experiments got other stored names ({old: new}: one was renamed, or moved
    into / out of another experiment). Each star's movies that were in `old` are in
    `new` now, its colour is under the new name and its fingerprint follows. Returns
    how many stars changed (0 too when the file cannot be read just now - nothing is
    written then, nothing is lost)."""
    names = {str(o): str(n) for o, n in (names or {}).items() if o and n and str(o) != str(n)}
    if not names:
        return 0
    with _LOCK:
        try:
            stars = _read(strict=True)
            changed = 0
            for s in stars:
                hit = False
                for m in s.get("movies") if isinstance(s.get("movies"), list) else []:
                    if isinstance(m, dict) and str(m.get("group") or "") in names:
                        m["group"] = names[str(m["group"])]
                        hit = True
                gc = s.get("group_colours")
                if isinstance(gc, dict) and any(str(k) in names for k in gc):
                    new = {}
                    for k, v in gc.items():          # (two that become one: the first)
                        new.setdefault(names.get(str(k), k), v)
                    s["group_colours"] = new
                    hit = True
                if hit:
                    s["same"] = identity(str(s.get("page") or ""), s.get("view"),
                                         s.get("movies"), s.get("group_colours"))
                    changed += 1
            if changed:
                _write(stars)
            return changed
        except (OSError, ValueError):
            return 0


def set_picture(star_id: str, png: bytes) -> str:
    """Replace a star's small picture. '' when done."""
    with _LOCK:
        try:
            _save_picture(star_id, png)
        except (OSError, ValueError) as e:
            return _why(e)
        return ""


# ---------------------------------------------------------------------- words
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def when_text(star: dict) -> str:
    """'4 Dec 2026' ('' when the star has no date)."""
    try:
        d = datetime.fromisoformat(str(star.get("when")))
    except (TypeError, ValueError):
        return ""
    return f"{d.day} {_MONTHS[d.month - 1]} {d.year}"


def movies_text(star: dict) -> str:
    """'5 movies' / '1 movie'."""
    n = len(star.get("movies") or [])
    return f"{n} movie{'' if n == 1 else 's'}"


def file_name(star: dict, limit: int = 60) -> str:
    """The star's name as a file name (letters, digits, - _ . ( ) and spaces)."""
    name = "".join(ch if ch.isalnum() or ch in "-_. ()" else "_"
                   for ch in str(star.get("name") or ""))
    return name.strip(" ._")[:limit].strip(" ._") or "Starred graph"
