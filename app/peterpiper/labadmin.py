"""
PeterPiper 4.4: what an Admin can do for the lab (no Qt here - the windows are in
gui/admindlg.py, the view mode in gui/comparewin.py).

THE DOOR. Everything here that looks at, or changes, something of another person
needs an Admin whose password was checked: unlock(name, password) -> require().
An Admin without a password must set one first. The lock is only on PeterPiper's
doors: results are ordinary Excel / Prism files next to the movies, so real privacy
is who may open the folder (PRIVACY_LINE - said once, at the top of the Admin window).
Nothing here stores, logs or copies a password or its hash.

    unlock(name, password) / lock() / unlocked() / require()

LOOK AT SOMEONE'S ANALYSES (view only).
    open_view(person) -> View      their profile folder, and their Compare choices
                                   (experiments, names, colours ...) READ once into
                                   memory. The Compare window (CompareWindow(view=...))
                                   lists their analyses from history.indexed_runs(folder=)
                                   - only read - and never writes into their folder:
                                   the Admin stays the user in use, so everything
                                   PeterPiper remembers (stars, recent graphs, the log
                                   of saved files) goes to the ADMIN's own profile.
    view_save_folder(person)       where the Admin's saves of that view go: the Admin's
                                   own results place / Comparisons / <person>
    belongs_to(person, folder)     a folder inside that person's profile or results

SOMEONE LEFT THE LAB (users.mark_left / mark_back: the existing 'hidden' list plus a
'left' note; with a linked lab folder the lab list hides them on every computer).
    can_leave(name) -> why not ('' = fine; the last Admin cannot, nor can you yourself)
    mark_left(name) / mark_back(name)
    hand_over(person, to)          their list of analyses is ADDED to `to`'s list
                                   (history.merge_run_indexes - nothing overwritten, no
                                   file moved; each added run says 'from_user'), their
                                   remembered moves too; users.note_handed, so the runs
                                   count as `to`'s own (users.is_mine)

LAB OVERVIEW.
    overview(progress) -> one dict per person: role, movies analysed, analyses, last
    active, space (profile + their results folders), movies / analyses not found,
    back-up or second copy set. Only reads. overview_rows(rows) -> a table for Excel.

SHARE WITH EVERYONE.
    SHARE_KINDS                    the categories (saved settings, taught kinds of
                                   movie, Prism style templates): each is a folder of
                                   a profile and a file pattern. A NEW CATEGORY IS ONE
                                   MORE ENTRY IN THAT LIST.
    share_items(kind) / give({kind: [file names]}, to=None)
                                   copies; a person's own file of the same name is
                                   never replaced: the shared one is added next to it
                                   as '<name> (shared)'. give_summary(result) says what
                                   was given to whom.

BACK UP THE LAB.
    backup_lab(zip_path, progress) ONE zip with every person's profile (settings, list
                                   of analyses, Compare choices ...) through
                                   users.export_profile - WITHOUT password.json, without
                                   movies or result files; never overwrites a file.
    reset_password(name)           users.clear_password: the person sets a new one.
"""
from __future__ import annotations

import json
import os
import tempfile
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from . import history, users
from .safety import exists as _exists
from .safety import long_path, new_output_file, replace_own_file

PRIVACY_LINE = ("Results are ordinary Excel and Prism files: real privacy is who may open "
                "the folder.")
VIEW_NOTE = "Admins of this lab can view your analyses"
VIEW_NOTE_TIP = ("An Admin of this lab can open your list of analyses to look at them and "
                 "to make graphs from them - view only: nothing of yours is changed, moved "
                 "or deleted, and what the Admin saves goes to the Admin's own folder.")
SHARED_TAG = "shared"
BACKUP_ROOT = "PeterPiper lab back-up"


# ================================================================== the door
_unlocked: Optional[str] = None


def is_admin_now() -> bool:
    """Is the user in use an Admin (or developer) of this lab?"""
    me = users.current()
    return bool(me) and me in users.list_users() and users.is_admin(me)


def unlock(name: Optional[str], password: Optional[str]) -> None:
    """Open the Admin tools for `name`: the user in use, an Admin, WITH a password,
    and this is it. PermissionError (plain words) otherwise - then nothing is open."""
    global _unlocked
    _unlocked = None
    if not name or name != users.current() or not is_admin_now():
        raise PermissionError("Only an Admin of this lab can open the Admin tools.")
    if not users.has_password(name):
        raise PermissionError("Set a password first: the Admin tools open only with the "
                              "Admin's password.")
    if not users.check_password(name, password or ""):
        raise PermissionError("Not the right password.")
    _unlocked = name


def lock() -> None:
    global _unlocked
    _unlocked = None


def unlocked() -> Optional[str]:
    """The Admin whose password was checked - and who is still the user in use,
    still an Admin and still has a password - else None."""
    me = _unlocked
    if me and me == users.current() and is_admin_now() and users.has_password(me):
        return me
    return None


def require() -> str:
    """The Admin whose password was checked; PermissionError when there is none."""
    me = unlocked()
    if me is None:
        raise PermissionError("Only an Admin of this lab, after their password, can do this.")
    return me


# ==================================================================== people
def _read_json(p: Path) -> dict:
    """A small JSON file, only read ({} when it is not there or cannot be read)."""
    try:
        d = json.loads(Path(p).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def people() -> List[dict]:
    """Everyone with a profile here (merged-away spellings left out): [{name, role,
    state ('' = on the start list, 'left' = left the lab, 'removed' = taken off the
    list), text (the name as a list shows it)}] - the start list first."""
    visible = users.list_users()
    left = users.left_users()
    out = []
    for u in users.all_users():
        if users.merged_into(u):
            continue
        state = "" if u in visible else ("left" if u in left else "removed")
        text = u + {"left": "   (left the lab)", "removed": "   (not on the start list)"}.get(
            state, "")
        out.append(dict(name=u, role=users.role(u), state=state, text=text))
    out.sort(key=lambda p: (p["state"] != "", ))
    return out


def view_note_for(name: Optional[str]) -> str:
    """The small line 'Admins of this lab can view your analyses' for this person:
    shown when the lab has an Admin other than them (alone on a computer: '')."""
    if not name:
        return ""
    return VIEW_NOTE if [a for a in users.admins() if a != name] else ""


# ============================================================ view (view only)
@dataclass
class View:
    """Another person's analyses, opened by an Admin to LOOK (see the top)."""
    name: str
    folder: Path                    # their profile folder - only read
    admin: str                      # who looks
    prefs: dict = field(default_factory=dict)      # their compare_window.json, as read
    colours: dict = field(default_factory=dict)    # their compare_colours.json, as read
    state: str = ""                 # '' / 'left' / 'removed'


def open_view(person: str) -> View:
    """An Admin (password checked) looks at `person`'s analyses. PermissionError for
    anyone else; ValueError for a name that is no person here."""
    admin = require()
    who = next((p for p in people() if p["name"] == person), None)
    if who is None:
        raise ValueError(f"No user '{person}'.")
    folder = users.user_dir(person)
    return View(name=person, folder=folder, admin=admin,
                prefs=_read_json(folder / "compare_window.json"),
                colours=_read_json(folder / "compare_colours.json"), state=who["state"])


def check_view(view) -> None:
    """PermissionError unless this view may be shown now (the Compare window asks
    when it is made, so no other code path can show another person's analyses)."""
    if not isinstance(view, View) or require() != view.admin:
        raise PermissionError("Only an Admin of this lab, after their password, can look "
                              "at someone else's analyses.")


def view_save_folder(person: str) -> Path:
    """Where an Admin's saves from a view go: the Admin's OWN results place (the
    results folder they chose, else the usual 'PeterPiper results'), in
    Comparisons/<person>."""
    root = ""
    try:
        from . import cloud
        root = cloud.results_root()
    except Exception:                                              # noqa: BLE001
        root = ""
    base = Path(root) if root else users.results_home()
    return base / "Comparisons" / users.folder_name(person)


def _inside(path, folder) -> bool:
    a = os.path.normcase(os.path.abspath(str(path)))
    b = os.path.normcase(os.path.abspath(str(folder))).rstrip("\\/")
    return a == b or a.startswith(b + os.sep)


def belongs_to(person: str, folder) -> bool:
    """Is this folder inside `person`'s profile, or inside a results folder of
    theirs (OUTPUT_<movie>/<their folder>)?"""
    if _inside(folder, users.user_dir(person)):
        return True
    owner = users.owner_from_path(Path(str(folder)) / "x" / "x")
    kept = users.merged_into(person) or person
    return bool(owner) and owner.lower() == kept.lower()


# ========================================================== someone left the lab
def _lab():
    try:
        from . import labshare
        return labshare
    except Exception:                                              # noqa: BLE001
        return None


def can_leave(name: str) -> str:
    """'' when this person can be marked as 'left the lab', else why not."""
    if name not in users.list_users():
        return f"'{name}' is not on the start list."
    if name == users.current():
        return "That is you - another Admin can mark you as left."
    if users.is_admin(name) and not [a for a in users.admins() if a != name]:
        return f"'{name}' is the only Admin - make someone else Admin first."
    lab = _lab()
    try:
        if lab is not None and lab.linked_folder():
            e = lab.person_of(name)
            if e is not None and lab.would_leave_no_admin_lab(e["name"], "user"):
                return f"'{name}' is the lab's only Admin - make someone else Admin first."
    except Exception:                                              # noqa: BLE001
        pass
    return ""


def mark_left(name: str) -> None:
    """This person left the lab: their name leaves the start list (on every linked
    computer, with a lab folder); their profile, analyses and results are kept and
    an Admin can still look at them. ValueError when they cannot (the last Admin)."""
    admin = require()
    why = can_leave(name)
    if why:
        raise ValueError(why)
    lab = _lab()
    try:
        if lab is not None and lab._writable_link():               # noqa: SLF001
            e = lab.person_of(name)
            if e is not None:
                lab.lab_set_hidden(e["name"], True)
    except ValueError:
        raise
    except Exception:                                              # noqa: BLE001
        pass                               # the lab folder is away: this computer only
    users.mark_left(name, by=admin)


def mark_back(name: str) -> None:
    """The person is back: on the start list again (everything as they left it)."""
    require()
    users.mark_back(name)


def hand_over(person: str, to: str) -> dict:
    """`person`'s list of analyses is ADDED to `to`'s list, so the analyses show up
    for `to` (Compare, recent analyses). No file is moved or changed; who made each
    analysis stays recorded (in its file, and 'from_user' in the list). Nothing of
    `to`'s own list is replaced. Returns {runs, movies, to} (what was new for `to`)."""
    admin = require()
    if person == to:
        raise ValueError("Choose another person to hand the analyses to.")
    if person not in users.all_users() or users.merged_into(person):
        raise ValueError(f"No user '{person}'.")
    if to not in users.list_users():
        raise ValueError(f"'{to}' is not on the start list.")
    src = history.read_index_in(users.user_dir(person))
    theirs = {key: dict(ent, runs=[dict(r, from_user=str(r.get("from_user") or person))
                                   for r in ent.get("runs", [])])
              for key, ent in src.items()}
    dst = users.user_dir(to)
    dst.mkdir(parents=True, exist_ok=True)

    def count(idx: dict) -> Tuple[int, int]:
        return sum(len(e.get("runs", [])) for e in idx.values()), len(idx)
    with history._IndexLock(folder=dst):                           # noqa: SLF001
        mine = history.read_index_in(dst, strict=True)     # unreadable: nothing written
        merged = history.merge_run_indexes(mine, theirs)
        (r0, m0), (r1, m1) = count(mine), count(merged)
        if merged != mine:
            with replace_own_file(dst / history.INDEX_NAME) as stream:
                stream.write(json.dumps(merged, indent=1).encode("utf-8"))
    # where their moved data is now ('My data is in...'): `to` needs that too
    moves = history._moves(users.user_dir(person))                 # noqa: SLF001
    if moves:
        have = history._moves(dst)                                 # noqa: SLF001
        keys = {(a.lower(), b.lower()) for a, b in have}
        new = [m for m in moves if (m[0].lower(), m[1].lower()) not in keys]
        if new:
            with replace_own_file(dst / history.MOVED_NAME) as stream:
                stream.write(json.dumps(have + new, indent=1).encode("utf-8"))
    users.note_handed(person, to, by=admin, runs=r1 - r0)
    return dict(runs=r1 - r0, movies=m1 - m0, to=to)


# =============================================================== lab overview
SESSION_DIRS = (history.SESSION_DIR,) + tuple(history.LEGACY_SESSION_DIRS)


def _results_dir(run_path: str) -> Path:
    """The results folder holding this run file (as gui.comparewin.results_folder)."""
    p = Path(str(run_path)).parent
    if p.name in SESSION_DIRS or p.name.startswith("Export_"):
        p = p.parent
    return p


def _tree_size(folder: Path) -> int:
    total = 0
    try:
        for root, _dirs, files in os.walk(long_path(folder)):
            for f in files:
                try:
                    total += os.path.getsize(os.path.join(root, f))
                except OSError:
                    pass
    except OSError:
        pass
    return total


def backup_of(name: str) -> Tuple[bool, str]:
    """(has a back-up or second copy?, what - in a few words) from this person's own
    choices on this computer (Storage & cloud, 'Keep in step', the lab folder)."""
    d = users.user_dir(name)
    st = _read_json(d / "storage.json")
    parts = []
    if st.get("copy_root"):
        parts.append("second copy of results")
    if st.get("backup_root"):
        parts.append("back-up folder")
    if _read_json(d / "sync.json").get("folder"):
        parts.append("profile kept in step")
    lab = _lab()
    try:
        if lab is not None and lab.linked_folder():
            sv = _read_json(d / "server.json")
            if sv.get("backup_on_close", True) or sv.get("backup_daily", True):
                parts.append("lab folder")
    except Exception:                                              # noqa: BLE001
        pass
    return bool(parts), ", ".join(parts)


def quick_counts(name: str) -> dict:
    """{movies, analyses, last} of this person's own list of analyses - read from
    the list alone (no drive is asked whether the files are still there)."""
    movies = analyses = 0
    last = ""
    for ent in history.read_index_in(users.user_dir(name)).values():
        own = [r for r in ent.get("runs", []) if r.get("tracked")
               and str(r.get("from_user") or name) == name]
        if own:
            movies += 1
            analyses += len(own)
            last = max([last, str(ent.get("last") or "")]
                       + [str(r.get("saved") or r.get("recorded") or "") for r in own])
    return dict(movies=movies, analyses=analyses, last=last)


def person_overview(person: dict) -> dict:
    """One row of the lab overview (only reads; may be slow on a sleeping drive)."""
    name = person["name"]
    folder = users.user_dir(name)
    idx = history.read_index_in(folder)
    moves = history._moves(folder)                                 # noqa: SLF001
    movies = analyses = no_movie = no_file = 0
    last = ""
    res_dirs: Dict[str, Path] = {}
    for ent in idx.values():
        own = [r for r in ent.get("runs", []) if r.get("tracked")
               and str(r.get("from_user") or name) == name]        # not the handed-over ones
        if not own:
            continue
        movies += 1
        analyses += len(own)
        last = max([last, str(ent.get("last") or "")]
                   + [str(r.get("saved") or r.get("recorded") or "") for r in own])
        paths = [q for q in ent.get("paths", []) if q]
        if paths and not any(_exists(history.resolve(q, moves)) for q in paths):
            no_movie += 1
        for r in own:
            rp = history.resolve(r["path"], moves)
            if not _exists(rp):
                no_file += 1
                continue
            rd = _results_dir(rp)
            res_dirs.setdefault(os.path.normcase(os.path.abspath(str(rd))), rd)
    keys = sorted(res_dirs)                 # a folder inside another is counted once
    tops = [k for i, k in enumerate(keys)
            if not any(k.startswith(o.rstrip("\\/") + os.sep) for o in keys[:i])]
    profile_bytes = _tree_size(folder)
    results_bytes = sum(_tree_size(res_dirs[k]) for k in tops)
    has_backup, backup_text = backup_of(name)
    return dict(name=name, role=users.ROLE_LABELS.get(person.get("role") or "user", "User"),
                state=person.get("state", ""), movies=movies, analyses=analyses,
                last=last, bytes=profile_bytes + results_bytes, profile_bytes=profile_bytes,
                results_bytes=results_bytes, missing_movies=no_movie, missing_files=no_file,
                backup=has_backup, backup_text=backup_text)


def overview(progress: Optional[Callable] = None) -> List[dict]:
    """The lab overview: one dict per person (person_overview). progress(fraction,
    text) is told who is being looked at; returning False from it stops early."""
    require()
    who = people()
    rows = []
    for i, p in enumerate(who):
        if progress is not None and progress(i / max(1, len(who)),
                                             f"Looking at {p['name']}'s analyses "
                                             f"({i + 1} of {len(who)})") is False:
            break
        rows.append(person_overview(p))
    if progress is not None:
        progress(1.0, "")
    return rows


def size_text(n: float) -> str:
    n = float(n or 0)
    for unit, div in (("GB", 1e9), ("MB", 1e6), ("KB", 1e3)):
        if n >= div:
            return f"{n / div:.1f} {unit}" if n < 10 * div else f"{n / div:.0f} {unit}"
    return f"{int(n)} bytes" if n else "0"


_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def day_text(iso: str) -> str:
    """'4 Dec 2026' ('' = never)."""
    try:
        d = datetime.fromisoformat(str(iso))
    except (TypeError, ValueError):
        return ""
    return f"{d.day} {_MONTHS[d.month - 1]} {d.year}"


OVERVIEW_HEAD = ["Name", "Role", "On the start list", "Movies analysed", "Saved analyses",
                 "Last active", "Space used (MB)", "Movies not found",
                 "Analysis files not found", "Back-up or second copy", "What"]


def overview_rows(rows: List[dict]) -> List[list]:
    """The overview as a table (a header line, then one line per person) for Excel."""
    out: List[list] = [list(OVERVIEW_HEAD)]
    for r in rows:
        out.append([r["name"], r["role"],
                    {"": "yes", "left": "no - left the lab"}.get(r["state"], "no"),
                    r["movies"], r["analyses"], day_text(r["last"]),
                    round(r["bytes"] / 1e6, 1), r["missing_movies"], r["missing_files"],
                    "yes" if r["backup"] else "no", r["backup_text"]])
    return out


# ========================================================= share with everyone
def _name_inside_json(path: Path, name: str) -> None:
    """A saved setting shows the name written INSIDE its file: the copy that had to
    be renamed says so there too."""
    try:
        blob = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(blob, dict) and isinstance(blob.get("name"), str):
            blob["name"] = name
            path.write_text(json.dumps(blob, indent=1), encoding="utf-8")
    except (OSError, ValueError):
        pass


@dataclass(frozen=True)
class ShareKind:
    """One category of 'Share with everyone': the files `pattern` in the sub-folder
    `folder` of a profile. rename: called (new file, new name) for a copy that had to
    get another name, when the name is also written inside the file."""
    key: str
    title: str
    folder: str
    pattern: str
    hint: str
    rename: Optional[Callable[[Path, str], None]] = None


# THE CATEGORIES. A new one is ONE MORE ENTRY HERE - the Share window, give() and
# its summary read this list and need no other change.
SHARE_KINDS: List[ShareKind] = [
    ShareKind("settings", "Saved settings", "Saved settings", "*.json",
              "Analysis and plot settings you saved under a name.", _name_inside_json),
    # the kinds of movie you taught (teach.py: one file each in teach.FOLDER) - the
    # others then find them under 'Do it like ...' on a movie with those channels
    ShareKind("taught", "Taught kinds of movie", "Taught movies", "*.json",
              "How you did a kind of movie ('Teach PeterPiper this kind of movie') - "
              "everyone can then pick it under 'Do it like ...'.", _name_inside_json),
    ShareKind("templates", "Prism style templates", "Prism style templates", "*.prism",
              "The Prism files that give every exported .prism its look."),
]


def share_kind(key: str) -> ShareKind:
    k = next((k for k in SHARE_KINDS if k.key == key), None)
    if k is None:
        raise ValueError(f"Not something that can be shared: {key}")
    return k


def share_items(key: str, owner: Optional[str] = None) -> List[Path]:
    """The files of this category in `owner`'s profile (default: the user in use),
    by name. Only looks (no folder is made)."""
    k = share_kind(key)
    d = users.user_dir(owner or users.current() or "") / k.folder
    try:
        return sorted((p for p in d.glob(k.pattern) if p.is_file()
                       and not p.name.startswith((".", "~$"))), key=lambda p: p.name.lower())
    except OSError:
        return []


def share_targets() -> List[str]:
    """Who 'everyone' is: every person on the start list, but not you."""
    me = users.current()
    return [u for u in users.list_users() if u != me]


def _give_file(src: Path, folder: Path, kind: ShareKind) -> Tuple[str, str]:
    """Copy src into folder without ever replacing a file. Returns (how, the name
    it has there): 'added' / 'added next to theirs' / 'has it already'."""
    import shutil
    data = src.read_bytes()
    dst = folder / src.name
    if not dst.exists():
        folder.mkdir(parents=True, exist_ok=True)
        with open(long_path(dst), "xb") as fh:           # exclusive: never over a file
            fh.write(data)
        shutil.copystat(src, dst, follow_symlinks=False)
        return "added", dst.name
    if dst.read_bytes() == data:
        return "has it already", dst.name
    i = 1
    while True:
        tag = SHARED_TAG if i == 1 else f"{SHARED_TAG} {i}"
        other = folder / f"{src.stem} ({tag}){src.suffix}"
        if not other.exists():
            break
        if kind.rename is None and other.read_bytes() == data:
            return "has it already", other.name
        if kind.rename is not None and _same_but_name(other, data):
            return "has it already", other.name
        i += 1
    with open(long_path(other), "xb") as fh:
        fh.write(data)
    if kind.rename is not None:
        kind.rename(other, other.stem)
    return "added next to theirs", other.name


def _same_but_name(path: Path, data: bytes) -> bool:
    """Two saved settings that differ only in the name written inside."""
    try:
        a, b = json.loads(path.read_text(encoding="utf-8")), json.loads(data.decode("utf-8"))
        if isinstance(a, dict) and isinstance(b, dict):
            a, b = dict(a), dict(b)
            a.pop("name", None)
            b.pop("name", None)
            return a == b
    except (OSError, ValueError):
        pass
    return False


def give(items: Dict[str, List[str]], to: Optional[List[str]] = None) -> dict:
    """Give these files of yours ({category key: [file names]}) to everyone (`to`:
    default share_targets()). Copies only: a person's own file of the same name is
    kept and the shared one is added as '<name> (shared)'. Returns {'people':
    [names], 'given': [(person, category title, file name there, how)],
    'problems': [(person, file, why)]}."""
    admin = require()
    people_ = list(to) if to is not None else share_targets()
    people_ = [p for p in people_ if p != admin and p in users.all_users()]
    given, problems = [], []
    for key, names in items.items():
        kind = share_kind(key)
        mine = {p.name: p for p in share_items(key, admin)}
        for nm in names:
            src = mine.get(nm)
            if src is None:
                problems.append(("", nm, "no longer in your profile"))
                continue
            for person in people_:
                try:
                    how, there = _give_file(src, users.user_dir(person) / kind.folder, kind)
                    given.append((person, kind.title, there, how))
                except OSError as exc:
                    problems.append((person, nm, str(exc)))
    return dict(people=people_, given=given, problems=problems)


def give_summary(result: dict) -> str:
    """What was given to whom, in a few plain lines."""
    given = result.get("given") or []
    if not result.get("people"):
        return "There is nobody else on the start list to give anything to."
    if not given and not result.get("problems"):
        return "Nothing was ticked."
    lines = []
    for person in result["people"]:
        mine = [g for g in given if g[0] == person]
        new = [g for g in mine if g[3] == "added"]
        aside = [g for g in mine if g[3] == "added next to theirs"]
        had = [g for g in mine if g[3] == "has it already"]
        parts = []
        if new:
            parts.append(f"{len(new)} added")
        if aside:
            parts.append(f"{len(aside)} added as '… ({SHARED_TAG})' - their own of that name "
                         f"was kept")
        if had:
            parts.append(f"{len(had)} they had already")
        lines.append(f"{person}: " + ("; ".join(parts) if parts else "nothing"))
    for person, nm, why in result.get("problems") or []:
        lines.append(f"Not given{' to ' + person if person else ''}: {nm} ({why})")
    return "\n".join(lines)


# ============================================================ back up the lab
BACKUP_README = """PeterPiper lab back-up

One folder per person: their PeterPiper profile - settings, saved settings, Prism
style templates, starred graphs, Compare choices and the LIST of their analyses.

NOT in here: the movies (.nd2), the result files (Excel, Prism, pictures, ROI
files - they stay next to the movies) and passwords.

To bring a person back on a computer: unzip this file, then in PeterPiper's first
window choose 'Import a profile...' and pick that person's folder. Nothing that is
already there is overwritten.
"""


def backup_name() -> str:
    return f"PeterPiper lab back-up {datetime.now():%Y-%m-%d}.zip"


def backup_lab(zip_path, progress: Optional[Callable] = None) -> dict:
    """ONE zip with every person's profile (users.export_profile's files), without
    passwords, movies or result files. Never replaces a file (a taken name gets _2,
    _3 ...). Returns {'path', 'people': [names], 'files': n}."""
    require()
    who = [p["name"] for p in people()]
    skip = (users.PASSWORD_FILE.lower(),)
    n_files = 0
    with new_output_file(Path(zip_path)) as (used, stream):
        with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as out, \
                tempfile.TemporaryDirectory() as tmp:
            out.writestr(f"{BACKUP_ROOT}/READ ME.txt", BACKUP_README.replace("\n", "\r\n"))
            listing = []
            for i, name in enumerate(who):
                if progress is not None:
                    progress(i / max(1, len(who)), f"{name} ({i + 1} of {len(who)})")
                one = Path(tmp) / f"p{i}.zip"
                try:
                    users.export_profile(name, one)
                    with zipfile.ZipFile(one) as z:
                        for m in z.infolist():
                            leaf = m.filename.rsplit("/", 1)[-1].lower()
                            if m.is_dir() or leaf in skip or leaf.endswith(".nd2"):
                                continue
                            out.writestr(f"{BACKUP_ROOT}/{m.filename}", z.read(m))
                            n_files += 1
                    listing.append(dict(name=name, role=users.role(name),
                                        left=users.has_left(name),
                                        on_start_list=name in users.list_users()))
                except (OSError, ValueError, zipfile.BadZipFile) as exc:
                    listing.append(dict(name=name, problem=str(exc)))
                finally:
                    try:
                        one.unlink()
                    except OSError:
                        pass
            out.writestr(f"{BACKUP_ROOT}/people.json", json.dumps(
                dict(made=datetime.now().isoformat(timespec="seconds"), people=listing),
                indent=1))
    if progress is not None:
        progress(1.0, "")
    return dict(path=str(used), people=who, files=n_files)


def reset_password(name: str) -> None:
    """A forgotten password: the person has none any more and sets a new one
    themselves (first window > More > Password...)."""
    admin = require()
    if name not in users.all_users():
        raise ValueError(f"No user '{name}'.")
    if name == admin:
        raise ValueError("That is your own password - change it in 'Who is using it?' "
                         "(More > Password...).")
    users.clear_password(name)
