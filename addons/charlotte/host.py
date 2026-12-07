"""
The addon's one link to PeterPiper: the API object it was started with
(peterpiper/addons.py, class Api). Everything else in this folder goes through
these few functions, so the game has no import of PeterPiper's own code.

    set_api(api)              addon.py's start(api) / stop(api)
    load() / save(dict)       this user's webs (the addon's own store)
    old_store()               what PeterPiper 1.1 - 4.0 kept for this user
                              (its file charlotte.json - only read, never written)
    on / off(event, fn)       PeterPiper's events
    add_button(window, w)     a widget at the right end of a window's status line
    part(name)                a module of PeterPiper itself, or None (used, each
                              time guarded, for: the movie queue's position of a
                              movie, the never-overwrite file writer)
"""
from __future__ import annotations

API = None


def set_api(api) -> None:
    global API
    API = api


def load() -> dict:
    if API is None:
        return {}
    d = API.load()
    return dict(d) if isinstance(d, dict) else {}


def save(d: dict) -> None:
    if API is not None:
        API.save(d)


def part(name: str):
    return API.part(name) if API is not None else None


def old_store() -> dict:
    try:
        d = part("userprefs").load("charlotte")
        return d if isinstance(d, dict) else {}
    except Exception:                                              # noqa: BLE001
        return {}


def on(event: str, fn) -> None:
    if API is not None:
        API.on(event, fn)


def off(event: str, fn) -> None:
    if API is not None:
        API.off(event, fn)


def add_button(window, widget) -> bool:
    return bool(API is not None and API.add_button(window, widget))
