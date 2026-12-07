"""
Charlotte's Web - the addon's entry file (PeterPiper 4.5 on).

    start(api)          PeterPiper starts the addon: the game follows the events
    stop(api)           ... and lets go of them again (Remove, or PeterPiper ends)
    open(api, parent)   the 'Open' button of the Addons window: the web window

The game itself is web.py (the window, the collection), draw.py (the pictures),
themes.py and words.py. host.py is its one link to PeterPiper.
"""
from __future__ import annotations

from . import host


def start(api) -> None:
    host.set_api(api)
    from . import web
    web.install()


def stop(api) -> None:
    try:
        from . import web
        web.uninstall()
    finally:
        host.set_api(None)


def open(api, parent=None):                                        # noqa: A001
    from . import web
    return web.open_window(parent)
