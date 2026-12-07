"""
V2.8: the log of everything PeterPiper saved - so you can always find your files.

Every save (an export, a Compare / average save, a graph, a batch analysis) adds
one line to 'saved_files_log.jsonl' next to PeterPiper's settings: when, what, the
name you gave it, the folder and every file written. 'Saved files...' (start
window, File menu, Compare window) lists them newest first; double-click opens
the file or its folder. The log only lists paths - deleting a line or the log
never touches your files.

4.5 'What goes where': a second, short list of what PeterPiper copied by itself
(to your copy folder, to the lab folder) - when, which kinds of file, how many,
from which results folder:

    record_sent(place, kinds, source, dest, files)   one finished copy
    sent_entries()                                   newest first
    last_sent_text()          'Nothing sent yet' / '3 export files to the lab folder,
                              12 minutes ago'
    copied_to(entry)          for a line of the saved-files log: ['copy', 'lab'] ...
    copied_to_text(entry)     ... in words: 'copy folder, lab folder' (or '')
"""
from __future__ import annotations

import datetime as dt
import json
import os
import threading
from pathlib import Path
from typing import Dict, List, Optional, Sequence

LOG_NAME = "saved_files_log.jsonl"


def log_path() -> Path:
    from .config import _settings_file
    return _settings_file().parent / LOG_NAME


def record(kind: str, name: str, files: Sequence[str], detail: str = "") -> None:
    """Add one save to the log (best effort - never raises into the caller)."""
    files = [str(f) for f in files if f]
    if not files:
        return
    try:
        import os
        try:
            folder = os.path.commonpath([str(Path(f).parent) for f in files])
        except ValueError:                          # files on different drives
            folder = str(Path(files[0]).parent)
        entry = dict(when=dt.datetime.now().isoformat(timespec="seconds"), kind=str(kind),
                     name=str(name), folder=folder, files=files, detail=str(detail))
        p = log_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry) + "\n")
    except Exception:                                              # noqa: BLE001
        pass


def entries() -> List[dict]:
    """Every logged save, newest first (unreadable lines are skipped)."""
    out = []
    try:
        for line in log_path().read_text(encoding="utf-8").splitlines():
            try:
                d = json.loads(line)
                if isinstance(d, dict) and d.get("files"):
                    out.append(d)
            except ValueError:
                continue
    except OSError:
        return []
    return sorted(out, key=lambda d: str(d.get("when", "")), reverse=True)


# ============================================== 4.5: what was copied by itself
SENT_NAME = ".sent_files_log.jsonl"     # this computer's own list (see sent_path)
SENT_KEEP = 1000                        # lines kept (the oldest are dropped) ...
SENT_BYTES = 400_000                    # ... and at most about this many bytes
SENT_FILES_MAX = 300                    # file paths kept per line
PLACES = ("copy", "lab")
PLACE_WORDS = {"copy": "your copy folder", "lab": "the lab folder"}
PLACE_SHORT = {"copy": "copy folder", "lab": "lab folder"}
KIND_ORDER = ("saves", "exports", "pictures", "compare", "movies")
_FILE_WORDS = {"saves": ("save", "saves"), "exports": ("export file", "export files"),
               "pictures": ("big picture", "big pictures"),
               "compare": ("Compare or graph file", "Compare and graph files"),
               "movies": ("movie", "movies")}
# a line of the saved-files log -> the kind of file it is in 'What goes where'
ENTRY_KIND = {"export": "exports", "saved": "saves", "session": "saves", "run": "saves",
              "compare": "compare", "graph": "compare", "kinetics": "compare"}
_sent_lock = threading.Lock()


def sent_path() -> Path:
    """The list of what was copied by itself. It is about THIS computer's folders,
    so it stays on this computer (a file whose name starts with a dot is never
    carried to another computer with the profile), and it is kept short."""
    return log_path().parent / SENT_NAME


def _trim_sent(p: Path) -> None:
    try:
        if p.stat().st_size <= SENT_BYTES * 3 // 2:
            return
        lines = p.read_text(encoding="utf-8").splitlines()
        keep, size = [], 0
        for line in reversed(lines[-SENT_KEEP:]):
            size += len(line) + 1
            if keep and size > SENT_BYTES:
                break
            keep.append(line)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text("\n".join(reversed(keep)) + "\n", encoding="utf-8")
        os.replace(tmp, p)
    except OSError:
        pass


def record_sent(place: str, kinds: Dict[str, int], source="", dest="",
                files: Sequence[str] = ()) -> None:
    """One finished automatic copy: `place` 'copy' (your copy folder) or 'lab' (the
    lab folder), kinds {kind of file: how many were copied}, the results folder they
    came from, the folder they went to and the files copied. Nothing is written when
    nothing was copied. Best effort - never raises into the caller; any thread."""
    try:
        kinds = {str(k): int(n) for k, n in dict(kinds).items() if int(n) > 0}
        if not kinds:
            return
        files = [str(f) for f in files if f]
        entry = dict(when=dt.datetime.now().isoformat(timespec="seconds"), place=str(place),
                     kinds=kinds, n=sum(kinds.values()), source=str(source or ""),
                     dest=str(dest or ""), files=files[:SENT_FILES_MAX])
        if len(files) > SENT_FILES_MAX:
            entry["more"] = True
        p = sent_path()
        with _sent_lock:
            p.parent.mkdir(parents=True, exist_ok=True)
            with open(p, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry) + "\n")
            _trim_sent(p)
    except Exception:                                              # noqa: BLE001
        pass


def sent_entries() -> List[dict]:
    """Every copy in the list, newest first (unreadable lines are skipped)."""
    out = []
    try:
        for line in sent_path().read_text(encoding="utf-8").splitlines():
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if isinstance(d, dict) and isinstance(d.get("kinds"), dict) and d.get("place"):
                out.append(d)
    except OSError:
        return []
    out.reverse()                                   # same second: the later line first
    return sorted(out, key=lambda d: str(d.get("when", "")), reverse=True)


def _when(iso) -> Optional[dt.datetime]:
    try:
        return dt.datetime.fromisoformat(str(iso))
    except (TypeError, ValueError):
        return None


def ago_text(iso, now: Optional[dt.datetime] = None) -> str:
    """'just now', '12 minutes ago', '3 hours ago', 'yesterday', 'on 3 Dec 2026'."""
    t = _when(iso)
    if t is None:
        return ""
    now = now or dt.datetime.now()
    s = (now - t).total_seconds()
    if s < 60:
        return "just now"
    if s < 3600:
        n = int(s // 60)
        return f"{n} minute{'s' if n != 1 else ''} ago"
    if t.date() == now.date():
        n = int(s // 3600)
        return f"{n} hour{'s' if n != 1 else ''} ago"
    if (now.date() - t.date()).days == 1:
        return "yesterday"
    return f"on {t.day} {t:%b %Y}"


def kinds_text(kinds: Dict[str, int]) -> str:
    """{'saves': 1, 'exports': 3} -> '1 save and 3 export files'."""
    parts = []
    for k in list(KIND_ORDER) + sorted(set(kinds) - set(KIND_ORDER)):
        try:
            n = int(kinds.get(k) or 0)
        except (TypeError, ValueError):
            n = 0
        if n > 0:
            one, many = _FILE_WORDS.get(k, ("file", "files"))
            parts.append(f"{n} {one if n == 1 else many}")
    if len(parts) > 1:
        return ", ".join(parts[:-1]) + " and " + parts[-1]
    return parts[0] if parts else ""


def last_sent_text(now: Optional[dt.datetime] = None) -> str:
    """The newest copy in plain words, e.g. '3 export files to the lab folder, 12
    minutes ago' (the same files to the other place within two minutes are said
    together: '... to your copy folder and the lab folder') - or 'Nothing sent yet'."""
    ents = sent_entries()
    if not ents:
        return "Nothing sent yet"
    e = ents[0]
    places = [str(e.get("place"))]
    if len(ents) > 1:
        o, a, b = ents[1], _when(e.get("when")), _when(ents[1].get("when"))
        if o.get("place") != e.get("place") and o.get("kinds") == e.get("kinds") \
                and a is not None and b is not None and abs((a - b).total_seconds()) <= 120:
            places.append(str(o.get("place")))
    places.sort(key=lambda p: PLACES.index(p) if p in PLACES else 9)
    where = " and ".join(PLACE_WORDS.get(p, p) for p in places)
    return f"{kinds_text(e.get('kinds') or {})} to {where}, {ago_text(e.get('when'), now)}"


def _path_key(p) -> str:
    from .safety import plain_path
    return os.path.normcase(os.path.normpath(plain_path(str(p)))).rstrip("\\/")


def sent_index(sent: Optional[List[dict]] = None) -> dict:
    """For copied_to: {"files": {file: {places}}, "wide": [lines that list only a part
    of their files]} - read the list once for a whole window."""
    files: Dict[str, set] = {}
    wide = []
    for e in (sent_entries() if sent is None else sent):
        place = str(e.get("place"))
        for f in e.get("files") or []:
            files.setdefault(_path_key(f), set()).add(place)
        if e.get("more"):
            wide.append(e)
    return {"files": files, "wide": wide}


def copied_to(entry: dict, index: Optional[dict] = None) -> List[str]:
    """Where PeterPiper also copied the files of one line of the saved-files log:
    [] / ['copy'] / ['lab'] / ['copy', 'lab']. A copy counts when one of the
    line's files is in it (a copy too big to list all its files: when it came from
    the same results folder, held that kind of file and was made afterwards)."""
    index = sent_index() if index is None else index
    got = set()
    for f in entry.get("files") or []:
        got |= index["files"].get(_path_key(f), set())
    if index["wide"] and len(got) < len(PLACES):
        kind = ENTRY_KIND.get(str(entry.get("kind")))
        kinds = {kind, "pictures"} if kind == "exports" else {kind}   # (an export's TIFFs)
        folder = _path_key(entry.get("folder") or "")
        when = str(entry.get("when") or "")
        for e in index["wide"]:
            src = _path_key(e.get("source") or "")
            if kind and src and kinds & set(e.get("kinds") or {}) and \
                    (folder == src or folder.startswith(src + os.sep)) and \
                    str(e.get("when") or "") >= when:
                got.add(str(e.get("place")))
    return [p for p in PLACES if p in got]


def copied_to_text(entry: dict, index: Optional[dict] = None) -> str:
    """'copy folder', 'lab folder', 'copy folder, lab folder' or ''."""
    return ", ".join(PLACE_SHORT[p] for p in copied_to(entry, index))
