"""
PeterPiper 4.4 - the last step of an update in this folder (Python's own library
only: app/PeterPiper.py calls finish_at_start() before anything else is loaded).

updater.apply_in_place() prepares an update completely before one program file is
touched: every new file is written and checked in a staging folder, every file
that will be replaced or removed is copied to the backup folder, and then a small
list of what is left to do is written:

    <program folder>/_update_backup/update_in_progress.json
        {"backup": "<old version>_<time>", "staging": "<old version>_<time>.new",
         "put": [...], "new": [...], "remove": [...], "last": [...],
         "sha": {file: the SHA-256 its new content must have}}

finish() then only MOVES files (each move is all-or-nothing):
  1. "put":    the staged program files, into place;
  2. "remove": files the old release had and the new one no longer has;
  3. "last":   the list of the release's files, then the two launchers.
When all is done the staging folder and the list are removed.

If something stops it:
  - a file cannot be written (in use, no permission): everything already moved is
    put back from the backup, so the folder is the old version again, complete;
  - the computer goes off in the middle: the list is still there, and the next
    start of PeterPiper finishes the update first (finish_at_start) - or, if that
    is not possible, puts the old version back the same way.
Either way the launchers and app/ belong to the same version when it ends.
Never touched: anything that is not named in the list, and so nothing of yours.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import time
from pathlib import Path
from typing import Callable, List, Optional

BACKUP_DIR = "_update_backup"
JOURNAL = "update_in_progress.json"
QUIET_S = 60.0          # finish_at_start leaves a list younger than this to the
#                         PeterPiper that is writing it right now (a second window)


def journal_path(folder) -> Path:
    return Path(folder) / BACKUP_DIR / JOURNAL


def inside(folder, rel: str) -> Optional[Path]:
    """<folder>/<rel> when rel is a plain relative path that stays inside the
    folder, else None."""
    rel = str(rel).replace("\\", "/")
    parts = rel.split("/")
    if not rel or rel.startswith("/") or ".." in parts or "" in parts or ":" in rel:
        return None
    folder = Path(folder)
    dst = folder / rel
    try:
        root = str(folder.resolve()).rstrip(os.sep) + os.sep
        if not (str(dst.resolve()) + os.sep).startswith(root):
            return None
    except OSError:
        return None
    return dst


def _move(src: Path, dst: Path) -> None:
    """One all-or-nothing move; a file that is busy for a moment (a virus
    scanner looking at it) gets a few tries."""
    for attempt in range(5):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if attempt == 4:
                raise
            time.sleep(0.2)


def _read(folder) -> Optional[dict]:
    try:
        j = json.loads(journal_path(folder).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(j, dict) or not j.get("backup") or not j.get("staging"):
        return None
    for key in ("put", "new", "remove", "last"):
        if not isinstance(j.get(key), list):
            j[key] = []
    if not isinstance(j.get("sha"), dict):
        j["sha"] = {}
    return j


def _drop_empty_folders(folder: Path, rel: str) -> None:
    """Remove the folders a removed file leaves empty (never the program folder)."""
    d = (folder / rel).parent
    try:
        while d != folder and folder in d.parents:
            d.rmdir()                                   # only works when empty
            d = d.parent
    except OSError:
        pass


def roll_back(folder, j: dict) -> List[str]:
    """Put the old version back: every file already moved comes back from the
    backup, a file the update added is taken away again. Returns what could not
    be put back (empty = the folder is the old version again)."""
    folder = Path(folder)
    backup = folder / BACKUP_DIR / str(j["backup"])
    staging = folder / BACKUP_DIR / str(j["staging"])
    problems: List[str] = []
    new = set(j["new"])
    removed = set(j["remove"])
    for rel in list(reversed(j["last"])) + list(reversed(j["put"])) + list(j["remove"]):
        dst = inside(folder, rel)
        if dst is None:
            continue
        try:
            old = backup / rel
            if rel in removed:
                touched = not dst.exists()              # it was taken away
            else:
                touched = not (staging / rel).is_file()  # its new file was moved in
            if not touched:
                continue
            if old.is_file():
                tmp = dst.with_name(dst.name + ".update-tmp")
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(old, tmp)
                _move(tmp, dst)
            elif rel in new and dst.is_file():
                dst.unlink()                            # it was added by this update
        except OSError as exc:
            problems.append(f"{rel}: {exc}")
    if not problems:
        shutil.rmtree(staging, ignore_errors=True)
        try:
            journal_path(folder).unlink()
        except OSError:
            pass
    return problems


def finish(folder, hook: Optional[Callable[[str], object]] = None) -> Optional[dict]:
    """Do what the list of an update still names (see the top of this file).
    None when no update is waiting; else the list, when everything is in place.
    A problem puts the old version back and is raised as RuntimeError."""
    folder = Path(folder)
    j = _read(folder)
    if j is None:
        return None
    staging = folder / BACKUP_DIR / str(j["staging"])
    try:
        for rel in j["put"]:
            _put(folder, staging, rel, hook, j["sha"])
        for rel in j["remove"]:
            dst = inside(folder, rel)
            if dst is not None and dst.is_file():
                if hook:
                    hook(rel)
                dst.unlink()
                _drop_empty_folders(folder, rel)
        for rel in j["last"]:
            _put(folder, staging, rel, hook, j["sha"])
    except Exception as exc:                                       # noqa: BLE001
        left = roll_back(folder, j)
        text = (f"A program file could not be replaced ({exc}). PeterPiper was put back "
                "as it was before the update.")
        if left:
            text = (f"A program file could not be replaced ({exc}), and the old files could "
                    f"not all be put back ({'; '.join(left[:3])}). Unpack the PeterPiper zip "
                    "again over this folder; the replaced files are in "
                    f"{folder / BACKUP_DIR / str(j['backup'])}.")
        raise RuntimeError(text) from exc
    shutil.rmtree(staging, ignore_errors=True)
    try:
        journal_path(folder).unlink()
    except OSError:
        pass
    return j


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _put(folder: Path, staging: Path, rel: str, hook, sha: dict) -> None:
    dst = inside(folder, rel)
    if dst is None:
        return
    src = staging / rel
    if not src.is_file():
        # moved in at an earlier try - but only if the file in place IS the new one
        want = sha.get(rel)
        if want and (not dst.is_file() or _sha(dst) != want):
            raise OSError(f"the new {rel} is missing")
        return
    if hook:
        hook(rel)
    dst.parent.mkdir(parents=True, exist_ok=True)
    _move(src, dst)


def finish_at_start(folder) -> str:
    """Called at every start, before the program is loaded: finishes an update
    that was cut off (the computer went off in the middle). Returns '' (nothing
    was waiting), 'finished' or 'put back'. Never raises and never touches a
    developer copy (a git folder)."""
    try:
        folder = Path(folder)
        jp = journal_path(folder)
        if not jp.is_file() or (folder / ".git").exists():
            return ""
        if time.time() - jp.stat().st_mtime < QUIET_S:
            return ""
        try:
            return "finished" if finish(folder) is not None else ""
        except RuntimeError:
            return "put back"
    except Exception:                                              # noqa: BLE001
        return ""
