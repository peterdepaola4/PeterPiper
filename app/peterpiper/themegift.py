"""
PeterPiper 4.4: one colour theme of your own.

Every user has the two basic themes (dark / light) and ONE colour theme that is theirs
for good; the others stay locked (gui/theme.py shows them greyed, with a lock, and says
nothing more). Which colour: it depends on the HOUR the user first gets it on this
computer - everyone who starts within the same hour gets the same one - mixed with a
random number this computer made once, so nobody can work out which hour gives which
colour.

It cannot be re-rolled:
  * the colour is kept in the user's own folder (theme_gift.json) and in a list on this
    computer (theme_gifts.json in the data folder) under the user's name: a name that
    is removed and made again gets the SAME colour back, also when its folder is gone;
  * making several accounts changes nothing within the hour (the same colour), and
    after MANY_NEW new names within DAY_S on one computer every further new name simply
    gets the colour that was given last - no new draw - until a day has passed.

    gift(name, colours, now=None)   the user's colour theme ("" without a name)
    note_new_user(name, now=None)   users.add_user tells when a name is made new

No Qt here. Harmless fun, like achievements.py: it never touches a result, never
changes a number and never uses the network. Deleting both files only means the
colour is drawn again.
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import time
from pathlib import Path
from typing import Dict, Optional, Sequence

LEDGER = "theme_gifts.json"
TOPIC = "theme_gift"
MANY_NEW = 3              # new names within DAY_S that still get their own draw
DAY_S = 24 * 3600.0
HOUR_S = 3600.0
_KEEP_MADE = 400          # the newest entries of 'made' that are kept

_cache: Dict[tuple, str] = {}


def _ledger_path() -> Path:
    from . import users
    return users.base_dir() / LEDGER


def _read() -> dict:
    try:
        d = json.loads(_ledger_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    if not isinstance(d, dict):
        d = {}
    if not isinstance(d.get("salt"), str) or len(d["salt"]) < 8:
        d["salt"] = secrets.token_hex(16)
    if not isinstance(d.get("gifts"), dict):
        d["gifts"] = {}
    if not isinstance(d.get("made"), list):
        d["made"] = []
    d["made"] = [m for m in d["made"] if isinstance(m, list) and len(m) == 2
                 and isinstance(m[0], str) and isinstance(m[1], (int, float))]
    return d


def _write_json(p: Path, d: dict) -> None:
    """In one step: the old file or the new one, never half of it. Never raises."""
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps(d, indent=1, sort_keys=True), encoding="utf-8")
        os.replace(tmp, p)
    except OSError:
        pass


def _key(name: str) -> str:
    from . import users
    return users.clean_name(name).lower()


def note_new_user(name: str, now: Optional[float] = None) -> None:
    """A name that was never here before was made now (users.add_user)."""
    if not name or not str(name).strip():
        return
    d = _read()
    k = _key(name)
    if k in d["gifts"] or any(m[0] == k for m in d["made"]):
        return
    d["made"] = (d["made"] + [[k, float(time.time() if now is None else now)]])[-_KEEP_MADE:]
    _write_json(_ledger_path(), d)


def draw(salt: str, hour: int, colours: Sequence[str]) -> str:
    """The colour of this hour on this computer."""
    h = hashlib.sha256(f"{salt}|{int(hour)}".encode("utf-8")).digest()
    return colours[int.from_bytes(h[:8], "big") % len(colours)]


def gift(name: Optional[str], colours: Sequence[str], now: Optional[float] = None) -> str:
    """The colour theme that is `name`'s own (one of `colours`), given now if they
    have none yet. "" without a name or without colours. Never raises."""
    try:
        return _gift(name, list(colours), now)
    except Exception:                                              # noqa: BLE001
        return ""


def _gift(name: Optional[str], colours: list, now: Optional[float]) -> str:
    if not name or not str(name).strip() or not colours:
        return ""
    from . import userprefs, users
    k = _key(name)
    ck = (str(users.base_dir()), k)
    if _cache.get(ck) in colours:
        return _cache[ck]
    t = float(time.time() if now is None else now)
    d = _read()
    theme = userprefs.load_for(name, TOPIC).get("theme")       # their own folder first
    if theme not in colours:
        theme = (d["gifts"].get(k) or {}).get("theme")          # this computer's list
    if theme not in colours:
        made = dict((m[0], m[1]) for m in d["made"])
        is_new = k in made
        theme = None
        if is_new:                       # many new names in a day: the last colour again
            recent = [g for g in d["gifts"].values() if isinstance(g, dict) and g.get("new")
                      and 0 <= t - float(g.get("at", 0)) < DAY_S and g.get("theme") in colours]
            if len(recent) >= MANY_NEW:
                theme = max(recent, key=lambda g: float(g.get("at", 0)))["theme"]
        if theme is None:
            theme = draw(d["salt"], int(float(made.get(k, t)) // HOUR_S), colours)
        d["gifts"][k] = {"theme": theme, "at": t, "new": bool(is_new)}
        _write_json(_ledger_path(), d)
    elif (d["gifts"].get(k) or {}).get("theme") != theme:       # known from their folder
        d["gifts"][k] = {"theme": theme, "at": t, "new": False}
        _write_json(_ledger_path(), d)
    own = userprefs.path_for(name, TOPIC)
    if own.parent.is_dir() and userprefs.load_for(name, TOPIC).get("theme") != theme:
        _write_json(own, {"theme": theme})
    _cache[ck] = theme
    return theme
