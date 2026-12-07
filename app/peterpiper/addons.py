"""
Addons (PeterPiper 4.5): small extra programs a person adds by hand.

An addon is ONE folder that holds everything it needs:

    addon.json     what it is (see MANIFEST below)
    addon.py       the entry file: start(api) [, stop(api)] [, open(api, parent)]
    README.md      what it does, for the person who adds it
    ...            its own scripts; the entry file imports them relatively
                   (from . import drawing)

'Add an addon...' copies that folder into <PeterPiper data>/Addons/<id> (the same
folder for every user of this computer) and writes down a fingerprint of its
files (SHA-256 over every file's name and bytes). At each start an addon whose
files are still the ones that were added is started; one whose files changed is
NOT started and is shown as 'changed since you added it' - remove it, or add it
again if the change is yours. 'Remove' puts the folder into the Recycle Bin /
Trash; what the addon kept for a user (Api.load / Api.save) is left alone.

An addon is a program: it runs inside PeterPiper with everything PeterPiper may
do on this computer. Nothing is downloaded, nothing is added without the user's
own click, and no addon comes with PeterPiper's download.

Safety for the analysis: every call into an addon (start, stop, open, its event
listeners through events.py) is guarded - an addon that fails is noted as
'could not start' / ignored and can never stop or change an analysis.

MANIFEST (addon.json, UTF-8):
    id        letters a-z, digits, _ ; 2-30 characters; starts with a letter
    name      shown in the Addons window
    version   text, e.g. "1.0"
    about     one line, shown under the name
    author, licence                      optional, shown in the hover text
    entry     the entry file (default "addon.py")
    readme    the Read me (default: the first file named README* / READ ME*)
    needs     the lowest PeterPiper version it works with, e.g. "4.5" (optional)

The API an addon gets (class Api) is small on purpose and stays the same
between versions; anything reached through Api.part() is PeterPiper's inside
and may change.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional

from . import __version__

DIR_NAME = "Addons"
MANIFEST = "addon.json"
ENTRY = "addon.py"
ID_RE = re.compile(r"^[a-z][a-z0-9_]{1,29}$")
MAX_FILES = 2000
MAX_BYTES = 200 * 1024 * 1024
SKIP_DIRS = {"__pycache__", ".git", ".idea", ".vscode"}
SKIP_FILES = {".DS_Store", "Thumbs.db", "desktop.ini"}
SKIP_SUFFIXES = {".pyc", ".pyo"}

OK, CHANGED, MISSING, PROBLEM, TOO_OLD = "ok", "changed", "missing", "problem", "too old"
CHANGED_WORDS = "changed since you added it"
CHANGED_NOTE = "Its files are not the ones you added"

_running: Dict[str, object] = {}        # id -> the entry module
_apis: Dict[str, "Api"] = {}
_problems: Dict[str, str] = {}          # id -> why it could not start


class AddonError(Exception):
    """Why a folder cannot be added - in plain words, shown to the user."""


# ------------------------------------------------------------------ places
def folder() -> Path:
    from . import users
    return users.base_dir() / DIR_NAME


def _registry_path() -> Path:
    return folder() / "addons.json"


def _load() -> Dict[str, dict]:
    try:
        d = json.loads(_registry_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in d.items() if isinstance(v, dict)} if isinstance(d, dict) else {}


def _save(d: Dict[str, dict]) -> None:
    p = _registry_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(d, indent=1, sort_keys=True), encoding="utf-8")
    tmp.replace(p)


# ------------------------------------------------------------------ reading a folder
def _files(root: Path) -> List[Path]:
    out = []
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(root)
        if any(part in SKIP_DIRS for part in rel.parts[:-1]):
            continue
        if p.name in SKIP_FILES or p.suffix.lower() in SKIP_SUFFIXES:
            continue
        out.append(p)
    return out


def fingerprint(root) -> str:
    """SHA-256 over every file's relative name and bytes (not __pycache__ and the
    like): the same files give the same text on every computer."""
    root = Path(root)
    h = hashlib.sha256()
    for p in _files(root):
        h.update(p.relative_to(root).as_posix().encode("utf-8"))
        h.update(b"\0")
        h.update(p.read_bytes())
        h.update(b"\0")
    return h.hexdigest()


def _version_tuple(text: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", str(text))[:3])


def find_readme(root: Path, named: str = "") -> Optional[Path]:
    if named and (root / named).is_file():
        return root / named
    for p in sorted(root.iterdir()):
        if p.is_file() and re.sub(r"[\s_]", "", p.stem).lower() == "readme":
            return p
    return None


def read_manifest(src) -> dict:
    """The addon in this folder: {id, name, version, about, author, licence, entry,
    readme, needs}. Raises AddonError (plain words) when it is not an addon."""
    src = Path(src)
    if not src.is_dir():
        raise AddonError("That is not a folder.")
    mf = src / MANIFEST
    if not mf.is_file():
        raise AddonError(f"This folder is not an addon: it has no {MANIFEST} file.")
    try:
        d = json.loads(mf.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise AddonError(f"Its {MANIFEST} cannot be read ({exc}).") from None
    if not isinstance(d, dict):
        raise AddonError(f"Its {MANIFEST} is not a list of settings.")
    aid = str(d.get("id") or "").strip()
    if not ID_RE.match(aid):
        raise AddonError(f"Its {MANIFEST} has no usable id (letters a-z, digits and _ , "
                         f"2 to 30 characters).")
    name = str(d.get("name") or "").strip()
    version = str(d.get("version") or "").strip()
    if not name or not version:
        raise AddonError(f"Its {MANIFEST} needs a name and a version.")
    entry = str(d.get("entry") or ENTRY).strip()
    if "/" in entry or "\\" in entry or not entry.endswith(".py") or not (src / entry).is_file():
        raise AddonError(f"Its entry file ({entry}) is not in the folder.")
    readme = find_readme(src, str(d.get("readme") or "").strip())
    if readme is None:
        raise AddonError("It has no Read me (a file named README).")
    files = _files(src)
    size = sum(p.stat().st_size for p in files)
    if len(files) > MAX_FILES or size > MAX_BYTES:
        raise AddonError(f"The folder is too big for an addon ({len(files)} files, "
                         f"{size / 1e6:.0f} MB) - is it the right folder?")
    needs = str(d.get("needs") or "").strip()
    return dict(id=aid, name=name[:60], version=version[:20],
                about=str(d.get("about") or "").strip()[:120],
                author=str(d.get("author") or "").strip()[:80],
                licence=str(d.get("licence") or d.get("license") or "").strip()[:60],
                entry=entry, readme=readme.name, needs=needs)


def too_old(needs: str) -> bool:
    """True when the addon asks for a newer PeterPiper than this one."""
    try:
        return bool(needs) and _version_tuple(needs) > _version_tuple(__version__)
    except Exception:                                              # noqa: BLE001
        return False


# ------------------------------------------------------------------ the list
def get(aid: str) -> Optional[dict]:
    return next((a for a in listing() if a["id"] == aid), None)


def listing() -> List[dict]:
    """Every added addon, by name: its registry entry plus `path`, `state` (ok /
    changed / missing / problem / too old), `note` (a line for the window),
    `running` and `can_open`."""
    out = []
    for aid, ent in _load().items():
        a = dict(ent, id=aid, path=str(folder() / aid))
        root = Path(a["path"])
        a["running"] = aid in _running
        a["can_open"] = a["running"] and callable(getattr(_running[aid], "open", None))
        if not (root / str(a.get("entry") or ENTRY)).is_file():
            a["state"], a["note"] = MISSING, "Its folder is gone - remove it from this list."
        elif not a["running"] and fingerprint(root) != a.get("fingerprint"):
            a["state"], a["note"] = CHANGED, CHANGED_NOTE
        elif too_old(str(a.get("needs") or "")):
            a["state"], a["note"] = TOO_OLD, f"It needs PeterPiper {a['needs']} or newer."
        elif aid in _problems:
            a["state"], a["note"] = PROBLEM, f"It could not start: {_problems[aid]}"
        else:
            a["state"], a["note"] = OK, str(a.get("about") or "")
        out.append(a)
    out.sort(key=lambda a: str(a.get("name") or "").lower())
    return out


# ------------------------------------------------------------------ add / remove
def _to_bin(path: Path) -> None:
    try:
        from . import platforms
        if platforms.move_to_trash(path):
            return
    except Exception:                                              # noqa: BLE001
        pass
    if path.exists():
        shutil.rmtree(path, ignore_errors=True)


def add(src, start_now: bool = True) -> dict:
    """Copy the addon in folder `src` into PeterPiper's own Addons folder (an
    addon of the same id is replaced: the old folder goes to the Recycle Bin),
    note its fingerprint and start it. Returns its listing() row."""
    src = Path(src)
    m = read_manifest(src)
    if too_old(m["needs"]):
        raise AddonError(f"It needs PeterPiper {m['needs']} or newer (this is {__version__}).")
    home = folder()
    home.mkdir(parents=True, exist_ok=True)
    dest = home / m["id"]
    try:
        if dest.resolve() == src.resolve() or home.resolve() in src.resolve().parents:
            raise AddonError("That folder is PeterPiper's own copy of an addon - choose the "
                             "folder you downloaded.")
    except OSError:
        pass
    stop(m["id"])
    tmp = home / f".adding_{m['id']}"
    if tmp.exists():
        shutil.rmtree(tmp, ignore_errors=True)
    try:
        tmp.mkdir(parents=True)
        for p in _files(src):
            to = tmp / p.relative_to(src)
            to.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, to)
        if dest.exists():
            _to_bin(dest)
        tmp.replace(dest)
    except OSError as exc:
        shutil.rmtree(tmp, ignore_errors=True)
        raise AddonError(f"It could not be copied ({exc}).") from None
    reg = _load()
    reg[m["id"]] = dict({k: v for k, v in m.items() if k != "id"},
                        added=datetime.now().isoformat(timespec="seconds"),
                        fingerprint=fingerprint(dest))
    _save(reg)
    _problems.pop(m["id"], None)
    if start_now:
        start(m["id"])
    return get(m["id"]) or dict(m)


def remove(aid: str) -> bool:
    """Stop the addon, put its folder into the Recycle Bin / Trash and take it off
    the list. What it kept for a user is left alone."""
    reg = _load()
    if aid not in reg:
        return False
    stop(aid)
    dest = folder() / aid
    if dest.exists():
        _to_bin(dest)
    reg.pop(aid, None)
    _save(reg)
    _problems.pop(aid, None)
    return True


# ------------------------------------------------------------------ what an addon gets
class Api:
    """What PeterPiper hands to an addon's start / stop / open.

        id, name, version     the addon's own, from its addon.json
        folder                where its files are (read them; do not write there)
        peterpiper            PeterPiper's version, e.g. "4.5.0"
        on(event, fn)         listen to an event of events.py (movie_opened,
                              roi_added, saved, exported, ...); taken off again
                              by itself when the addon stops
        off(event, fn)
        load() / save(dict)   a small store of the addon's own, one per user
                              (a JSON file in that user's PeterPiper folder)
        user()                the current user's name ('' = none)
        add_button(window, widget)   a small widget at the right end of an
                              analysis window's status line
        part(name)            a module of PeterPiper itself, or None - its inside,
                              which may change between versions
    """

    def __init__(self, entry: dict) -> None:
        self.id = str(entry["id"])
        self.name = str(entry.get("name") or self.id)
        self.version = str(entry.get("version") or "")
        self.folder = Path(entry["path"])
        self.peterpiper = __version__
        self._listening: List[tuple] = []

    # events
    def on(self, event: str, fn: Callable) -> Callable:
        from . import events
        events.on(event, fn)
        if (event, fn) not in self._listening:
            self._listening.append((event, fn))
        return fn

    def off(self, event: str, fn: Callable) -> None:
        from . import events
        events.off(event, fn)
        if (event, fn) in self._listening:
            self._listening.remove((event, fn))

    def _off_all(self) -> None:
        from . import events
        for event, fn in self._listening:
            events.off(event, fn)
        self._listening = []

    # the addon's own store
    @property
    def topic(self) -> str:
        return f"addon_{self.id}"

    def load(self) -> dict:
        from . import userprefs
        return userprefs.load(self.topic)

    def save(self, data: dict) -> None:
        from . import userprefs
        userprefs.save(self.topic, dict(data))

    def user(self) -> str:
        try:
            from . import users
            return users.current() or ""
        except Exception:                                          # noqa: BLE001
            return ""

    def add_button(self, window, widget) -> bool:
        try:
            window.statusBar().addPermanentWidget(widget)
            widget.show()
            return True
        except Exception:                                          # noqa: BLE001
            return False

    def part(self, name: str):
        try:
            return importlib.import_module(f"{__package__}.{name}")
        except Exception:                                          # noqa: BLE001
            return None


# ------------------------------------------------------------------ start / stop / open
def _module_name(aid: str) -> str:
    return f"pp_addon_{aid}"


def _import(aid: str, root: Path, entry: str):
    """The addon as a package of its own (pp_addon_<id>), so its files import one
    another relatively and never get mixed up with PeterPiper's or another addon's."""
    name = _module_name(aid)
    _forget_modules(aid)
    pkg_spec = importlib.util.spec_from_loader(name, loader=None, is_package=True)
    pkg = importlib.util.module_from_spec(pkg_spec)
    pkg.__path__ = [str(root)]
    sys.modules[name] = pkg
    spec = importlib.util.spec_from_file_location(f"{name}.{Path(entry).stem}", root / entry)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _forget_modules(aid: str) -> None:
    name = _module_name(aid)
    for k in [k for k in sys.modules if k == name or k.startswith(name + ".")]:
        sys.modules.pop(k, None)


def _words(exc: BaseException) -> str:
    t = f"{type(exc).__name__}: {exc}".strip().rstrip(":")
    return t if len(t) <= 160 else t[:157] + "..."


def start(aid: str) -> bool:
    """Start one added addon (nothing happens when it runs already). False - with
    the reason kept for the list - when it cannot or may not start."""
    if aid in _running:
        return True
    ent = _load().get(aid)
    if ent is None:
        return False
    root = folder() / aid
    entry = str(ent.get("entry") or ENTRY)
    _problems.pop(aid, None)
    if not (root / entry).is_file() or too_old(str(ent.get("needs") or "")):
        return False
    try:
        if fingerprint(root) != ent.get("fingerprint"):
            return False                              # changed: never started by itself
        api = Api(dict(ent, id=aid, path=str(root)))
        mod = _import(aid, root, entry)
        fn = getattr(mod, "start", None)
        if not callable(fn):
            raise AddonError("its entry file has no start(api)")
        fn(api)
    except BaseException as exc:                                   # noqa: BLE001
        if isinstance(exc, (KeyboardInterrupt, SystemExit)):
            raise
        _problems[aid] = _words(exc)
        try:
            api._off_all()
        except Exception:                                          # noqa: BLE001
            pass
        _forget_modules(aid)
        return False
    _running[aid], _apis[aid] = mod, api
    return True


def start_all() -> List[str]:
    """At the start of PeterPiper: start every added addon that is unchanged.
    Returns the ids that run. Never raises."""
    try:
        ids = list(_load())
    except Exception:                                              # noqa: BLE001
        return []
    for aid in ids:
        try:
            start(aid)
        except Exception:                                          # noqa: BLE001
            pass
    return sorted(_running)


def stop(aid: str) -> None:
    mod, api = _running.pop(aid, None), _apis.pop(aid, None)
    if mod is not None:
        fn = getattr(mod, "stop", None)
        if callable(fn):
            try:
                fn(api)
            except Exception:                                      # noqa: BLE001
                pass
    if api is not None:
        try:
            api._off_all()
        except Exception:                                          # noqa: BLE001
            pass
    _forget_modules(aid)


def stop_all() -> None:
    for aid in list(_running):
        stop(aid)


def open_addon(aid: str, parent=None):
    """The addon's own window (its open(api, parent)), or None. A failure is kept
    as the addon's note and returns None."""
    mod, api = _running.get(aid), _apis.get(aid)
    fn = getattr(mod, "open", None) if mod is not None else None
    if not callable(fn):
        return None
    try:
        return fn(api, parent)
    except Exception as exc:                                       # noqa: BLE001
        _problems[aid] = _words(exc)
        return None


def readme_text(aid: str) -> str:
    ent = _load().get(aid) or {}
    p = find_readme(folder() / aid, str(ent.get("readme") or ""))
    if p is None:
        return ""
    try:
        return p.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return ""
