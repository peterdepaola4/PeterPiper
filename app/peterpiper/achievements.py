"""
Hidden extras ("easter eggs") and achievements - PeterPiper 1.1.

For anyone reading the code: this is harmless fun. It only remembers which
hidden extras a user has found, in achievements.json in that user's own
PeterPiper folder (see userprefs.py). It never touches analysis results, never
changes a number, and never uses the network. Deleting achievements.json
simply hides the extras again.

    unlocked("palettes")      -> True / False
    unlock("palettes")        -> True the first time (newly found), else False
    found()                   -> {key: ISO date found}
    hidden_count()            -> how many extras of CATALOGUE are still hidden
    get / put                 -> small extra values an extra wants to keep
    set_target_user(name)     -> 'Who is using PeterPiper?': the user selected there
    name_flair(user)          -> how that user's name is decorated in the user list
                                 (a crown)

A key in achievements.json that is not in CATALOGUE (an extra of an older version)
stays in the file but is never shown or counted.

Whose extras: the current user's (users.current()). Before anyone is chosen - the
logo in "Who is using PeterPiper?" can be clicked too - an extra goes to the user
selected in that list (set_target_user), or, with nobody selected, into a
computer-level "pending" set that the next user to start takes over
(_claim_pending, done lazily by found() / unlock()).
"""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Dict, Optional

from . import events, userprefs

_TOPIC = "achievements"

# Every hidden extra, with the words shown once it is found (never before).
CATALOGUE: Dict[str, str] = {
    "palettes": "Colour palettes - you clicked the piper 20 times in a row.",
    "crown": "A crown before your name - the piper clicked 100 times in a row "
             "(or his name typed).",
}

_target: Optional[str] = None          # the user selected in 'Who is using PeterPiper?'


def set_target_user(name: Optional[str]) -> None:
    """'Who is using PeterPiper?' tells which user is selected in its list (None:
    nobody), so an extra found there (before anyone has started) is theirs."""
    global _target
    from . import users
    _target = users.clean_name(name) if name and str(name).strip() else None


# ------------------------------------------------------------------ the store
def _who() -> Optional[str]:
    """The user whose extras are read / written now (None: the computer-level
    pending set)."""
    from . import users
    return users.current() or _target


def _load() -> dict:
    from . import users
    if users.current() or not _target:
        return userprefs.load(_TOPIC)          # the current user's, or <data> itself
    return userprefs.load_for(_target, _TOPIC)


def _save(d: dict) -> None:
    from . import users
    if users.current() or not _target:
        userprefs.save(_TOPIC, d)
    else:
        userprefs.save_for(_target, _TOPIC, d)


def _claim_pending() -> None:
    """Extras found while no user was chosen (and nobody selected) belong to the
    user who starts next: move them into that user's file and clear them from the
    computer-level one."""
    from . import users
    if not users.current():
        return
    shared = users.base_dir() / f"{_TOPIC}.json"
    try:
        base = json.loads(shared.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    pending = base.get("pending") if isinstance(base, dict) else None
    if not pending or not isinstance(pending, dict):
        return
    d = userprefs.load(_TOPIC)
    f = d.setdefault("found", {})
    for k, when in pending.items():
        f.setdefault(str(k), str(when))
    userprefs.save(_TOPIC, d)
    for k in pending:
        base.get("found", {}).pop(k, None)
    base.pop("pending", None)
    try:
        tmp = shared.with_name(shared.name + ".tmp")
        tmp.write_text(json.dumps(base, indent=1, sort_keys=True), encoding="utf-8")
        tmp.replace(shared)
    except OSError:
        pass


def found() -> Dict[str, str]:
    try:
        _claim_pending()
    except Exception:                                              # noqa: BLE001
        pass
    return dict(_load().get("found", {}))


def unlocked(key: str) -> bool:
    return key in found()


def hidden_count() -> int:
    """How many extras of the catalogue this user has not found yet."""
    f = found()
    return sum(1 for k in CATALOGUE if k not in f)


def unlock(key: str) -> bool:
    found()                                     # take over anything found before
    d = _load()
    f = d.setdefault("found", {})
    if key in f:
        return False
    f[key] = datetime.now().isoformat(timespec="seconds")
    if _who() is None:                          # nobody chosen or selected: for the next user
        d.setdefault("pending", {})[key] = f[key]
    _save(d)
    events.emit("achievement", key=key)
    return True


def get(key: str, default: Any = None) -> Any:
    return _load().get("extra", {}).get(key, default)


def put(key: str, value: Any) -> None:
    d = _load()
    d.setdefault("extra", {})[key] = value
    _save(d)


def found_for(user: str) -> Dict[str, str]:
    """The extras another user has found (read-only)."""
    from . import users
    if users.current() and users.clean_name(user) == users.current():
        return found()
    return dict(userprefs.load_for(user, _TOPIC).get("found", {}))


# ------------------------------------------------------------- the user list
CROWN = "\U0001F451 "                           # a crown, before the name


def name_flair(user: str) -> Dict[str, Any]:
    """How to show `user`'s name in 'Who is using PeterPiper?':
    {"prefix", "suffix", "bold", "colour"}. Show it as prefix + name + suffix:
    a crown before the name once "crown" is found (for good), otherwise plain."""
    out: Dict[str, Any] = {"prefix": "", "suffix": "", "bold": False, "colour": None}
    try:
        if "crown" in found_for(user):
            out["prefix"] = CROWN
    except Exception:                                              # noqa: BLE001
        pass
    return out
