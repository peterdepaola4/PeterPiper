"""
"A new version is out" at the start (PeterPiper 4.3).

Until 4.3 PeterPiper only looked for a new version when someone pressed "Check for
updates", so many people never heard of one. Now the start window asks GitHub
quietly, at most once a day, for the newest version number and - if there is a
newer one - shows one line with "Update now". Updating itself is unchanged
(updater.py, gui/updatedlg.py): nothing is installed without a click.

What is sent: one request for the public release page of the project (the same as
"Check for updates"); nothing about the user, the computer or the data.

Switched off: the tick in the start window's "More" menu (remembered for this
computer), or the environment variable PETERPIPER_NO_UPDATE_CHECK=1 (IT). Never
asked from a developer copy (a git folder) - so the tests never use the network.

State (this computer, every user): <PeterPiper data>/update_check.json
    {"on": true, "last": ISO time of the last answer or try, "version": newest seen,
     "url": its release page}

No Qt here: the start window (gui/setup.py) runs check_now() in a background thread.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable, Optional

from . import __version__, users
from . import updater as U

STATE_NAME = "update_check.json"
EVERY_HOURS = 20                     # "once a day", also when started at the same hour
ENV_OFF = "PETERPIPER_NO_UPDATE_CHECK"


def state_path() -> Path:
    return users.base_dir() / STATE_NAME


def load_state() -> dict:
    try:
        d = json.loads(state_path().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_state(d: dict) -> None:
    """Best effort (a temporary file, then one os.replace); never raises."""
    try:
        p = state_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".pp-tmp")
        tmp.write_text(json.dumps(d, indent=1), encoding="utf-8")
        os.replace(tmp, p)
    except OSError:
        pass


def enabled() -> bool:
    """The user's choice (on unless switched off)."""
    return bool(load_state().get("on", True))


def set_enabled(on: bool) -> None:
    d = load_state()
    d["on"] = bool(on)
    _save_state(d)


def allowed(kind: Optional[str] = None) -> bool:
    """May this copy ask at all? Not when switched off (by the user or by IT) and
    never from a developer copy."""
    if os.environ.get(ENV_OFF, "").strip() not in ("", "0"):
        return False
    if (kind or U.kind_of_install()) == "developer":
        return False
    return enabled()


def due(now: Optional[datetime] = None, kind: Optional[str] = None) -> bool:
    """True when it is time to ask again (allowed, and the last time was more than
    EVERY_HOURS ago or never)."""
    if not allowed(kind):
        return False
    last = str(load_state().get("last") or "")
    try:
        then = datetime.fromisoformat(last)
    except ValueError:
        return True
    now = now or datetime.now()
    return now - then >= timedelta(hours=EVERY_HOURS) or then > now   # (a clock set back)


def newer_known(kind: Optional[str] = None) -> dict:
    """{"version", "url"} of a newer version seen at an earlier check - without
    asking again; {} when there is none (or telling is switched off)."""
    if not allowed(kind):
        return {}
    d = load_state()
    v = str(d.get("version") or "")
    try:
        if v and U.is_newer(v, __version__):
            return {"version": v, "url": str(d.get("url") or "")}
    except Exception:                                              # noqa: BLE001
        pass
    return {}


def check_now(fetch: Optional[Callable[[], dict]] = None,
              now: Optional[datetime] = None) -> dict:
    """Ask for the newest version (the network - call from a background thread) and
    remember the answer. {"version", "url"} when it is newer than this one, else {}.
    Never raises: no internet = {} (and tried again tomorrow, not at every start)."""
    d = load_state()
    d["last"] = (now or datetime.now()).isoformat(timespec="seconds")
    try:
        rel = (fetch or U.fetch_latest)()
        d["version"] = str(rel.get("version") or "")
        d["url"] = str(rel.get("url") or "")
    except Exception:                                              # noqa: BLE001
        _save_state(d)
        return {}
    _save_state(d)
    try:
        if d["version"] and U.is_newer(d["version"], __version__):
            return {"version": d["version"], "url": d["url"]}
    except Exception:                                              # noqa: BLE001
        pass
    return {}
