"""
PeterPiper 4.5: looking for files by name under a folder - fast, and it can be stopped.

Until 4.4 'Find them...' / 'I moved my movies or results' / 'My results are in a folder'
opened every folder under the chosen one, one after another - also the folders that
never hold a person's data (the hidden program folders such as AppData, Windows,
Program Files). Under C:\\Users that took 20 minutes, and it could not be stopped.

Two tools, both only READ folder listings (no file is opened, changed or moved here):

  walk(root, keep, stop)        every folder under `root`, several at a time, the shallow
                                ones first; program and system folders are passed over.
                                Yields (folder, names kept by `keep`, fraction done).
  ask_computer(names, root)     the files of these names that the computer's own search
                                list already knows (Windows Search; Spotlight on a Mac):
                                an answer within a second or two instead of minutes. Only
                                hints - a place that list does not cover is simply not in
                                the answer, so the caller still walks for what is left.

What is passed over (never the chosen folder itself - choose such a folder to look in it):
  - names starting with "$" or "." (the recycle bin, hidden Unix folders) - as before;
  - Windows: folders marked hidden (AppData, ProgramData, and the old "Application Data"
    style links, which are hidden too), and at the top of a drive Windows, Program Files
    and the like. A link folder that is NOT hidden is looked in - Box Drive's folder is
    one - but never twice, and never when it leads back to a folder above it;
  - Mac: Library inside a home folder, the system folders at the top of the disk, and
    program bundles (.app, .framework, .photoslibrary ...);
  - anywhere: node_modules, __pycache__, site-packages (installed programs' parts).
A cloud folder (Box, OneDrive, Google Drive) is looked in like any other.
"""
from __future__ import annotations

import os
import queue
import stat
import subprocess
import sys
import threading
from typing import Callable, Iterable, Iterator, List, Optional, Tuple

from .safety import long_path, plain_path

WORKERS = 8                       # folders listed at the same time (the wait is the disk's)
MAX_DEPTH = 60                    # folders inside folders: deeper is not looked in
ASK_SECONDS = 12.0                # the computer's search list: give up after this long
ASK_BATCH = 20                    # names per question
ASK_MAX_NAMES = 600               # more names than this: only the walk

SKIP_ANYWHERE = frozenset((
    "appdata", "node_modules", "__pycache__", "site-packages", "windowsapps",
    "_update_backup", "system volume information"))
SKIP_AT_DRIVE_TOP = frozenset((
    "windows", "windows.old", "program files", "program files (x86)", "programdata",
    "perflogs", "recovery", "msocache", "intel", "amd", "nvidia"))
SKIP_AT_MAC_TOP = frozenset((
    "system", "library", "private", "usr", "bin", "sbin", "dev", "cores", "opt", "etc",
    "var", "tmp", "applications", "network"))
SKIP_ENDINGS = (".app", ".framework", ".photoslibrary", ".musiclibrary", ".tvlibrary",
                ".bundle", ".lproj", ".xcodeproj")

_HIDDEN = getattr(stat, "FILE_ATTRIBUTE_HIDDEN", 2)
_REPARSE = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
_JUNCTION = getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", 0xA0000003)
_IS_WIN = os.name == "nt"
_IS_MAC = sys.platform == "darwin"


def _drive_top(folder: str) -> bool:
    """True for the top of a Windows drive or share ('D:\\', '\\\\server\\share')."""
    if not _IS_WIN:
        return False
    drive, rest = os.path.splitdrive(folder)
    return bool(drive) and rest.strip("\\/") == ""


def _mac_home(folder: str) -> bool:
    """True for a person's home folder on a Mac (/Users/<name>)."""
    if not _IS_MAC:
        return False
    f = folder.rstrip("/")
    return f == os.path.expanduser("~").rstrip("/") or os.path.dirname(f) == "/Users"


def passed_over(entry, folder: str, at_drive_top: bool = False, in_mac_home: bool = False,
                at_mac_top: bool = False) -> bool:
    """True for a subfolder (an os.DirEntry in `folder`) that is not looked in."""
    low = entry.name.lower()
    if low[:1] in ("$", ".") or low in SKIP_ANYWHERE or low.endswith(SKIP_ENDINGS):
        return True
    if at_drive_top and low in SKIP_AT_DRIVE_TOP:
        return True
    if (in_mac_home and low == "library") or (at_mac_top and low in SKIP_AT_MAC_TOP):
        return True
    if _IS_WIN:                                   # no extra disk access: scandir has these
        try:
            st = entry.stat(follow_symlinks=False)
        except OSError:
            return True
        if getattr(st, "st_file_attributes", 0) & _HIDDEN:
            return True
    return False


def is_link_folder(entry) -> bool:
    """Windows: True for a junction (a folder that is a link to another folder or drive,
    such as Box Drive's 'Box'). The walk looks in each such place once."""
    if not _IS_WIN:
        return False
    try:
        st = entry.stat(follow_symlinks=False)
    except OSError:
        return False
    return bool(getattr(st, "st_file_attributes", 0) & _REPARSE
                and getattr(st, "st_reparse_tag", 0) == _JUNCTION)


def list_folder(folder: str, keep: Callable[[str], bool],
                links: Optional[List[str]] = None) -> Tuple[List[str], List[str]]:
    """(subfolders to look in, names of the files `keep` wants) of one folder. A folder
    that cannot be read (no permission, a drive that went away) gives ([], []).
    links (a list): the subfolders that are link folders are put there instead."""
    subs: List[str] = []
    names: List[str] = []
    top, home, mac_top = _drive_top(folder), _mac_home(folder), _IS_MAC and folder == "/"
    try:
        with os.scandir(long_path(folder)) as it:
            for e in it:
                try:
                    if e.is_dir(follow_symlinks=False):
                        if not passed_over(e, folder, top, home, mac_top):
                            (links if links is not None and is_link_folder(e)
                             else subs).append(os.path.join(folder, e.name))
                    elif keep(e.name):
                        names.append(e.name)
                except OSError:
                    continue
    except OSError:
        pass
    return subs, names


def _real(path: str) -> str:
    """Where a folder really is (links followed), for comparing."""
    try:
        return os.path.normcase(os.path.realpath(path))
    except (OSError, ValueError):
        return os.path.normcase(os.path.abspath(path))


NEAR, USUAL, SLOW = 0, 1, 2       # the order folders are looked in (Walk)


class Walk:
    """Every folder under `root`: iterating gives (folder, [names of its files that
    keep(name) wants], the share done BEFORE this folder, 0 ... below 1). `workers`
    folders are listed at the same time. The order:
      1. the folders in `first` (inside root) with everything in them - the places where
         what is looked for is most likely (near where it used to be);
      2. the chosen folder itself and the rest, shallow folders before deep ones;
      3. what is inside a link folder (Box Drive's folder, a link to another drive) last:
         such a place is usually fetched from the internet and far slower (a few folders
         a second). `slow_place` then names it (else "").
    No folder is listed twice. The share done is counted in folders (looked in / known),
    never going back. Ends early when stop() is true or the caller stops asking (break /
    close()): the helper threads then end by themselves. Never raises for a folder it
    cannot read. looked / waiting: folders done / known and not yet looked in."""

    def __init__(self, root, keep: Callable[[str], bool],
                 stop: Optional[Callable[[], bool]] = None, workers: int = WORKERS,
                 first: Iterable = ()) -> None:
        self._st = _State(plain_path(str(root)), keep, stop, max(1, int(workers)),
                          [plain_path(str(f)) for f in first])
        self._gen = _walk(self._st)      # the state apart: nothing points back at Walk,
                                         # so letting go of it ends the helpers at once

    slow_place = property(lambda self: self._st.slow_place)
    looked = property(lambda self: self._st.looked)
    waiting = property(lambda self: self._st.waiting)

    def __iter__(self) -> "Walk":
        return self

    def __next__(self) -> Tuple[str, List[str], float]:
        return next(self._gen)

    def close(self) -> None:
        self._gen.close()


class _State:
    def __init__(self, root, keep, stop, workers, first) -> None:
        self.root, self.keep, self.stop, self.workers, self.first =             root, keep, stop, workers, first
        self.slow_place = ""
        self.looked = 0
        self.waiting = 0


def _walk(self: _State) -> Iterator[Tuple[str, List[str], float]]:
    if True:
        keep = self.keep
        tasks: "queue.PriorityQueue" = queue.PriorityQueue()
        results: "queue.Queue" = queue.Queue()
        quit_now = threading.Event()

        def helper() -> None:
            while True:
                kind, depth, _n, folder, slow = tasks.get()
                if kind < 0 or quit_now.is_set():
                    return
                links: List[str] = []
                try:
                    subs, names = list_folder(folder, keep, links)
                except Exception:                                  # noqa: BLE001
                    subs, names = [], []
                results.put((kind, depth, folder, slow, subs, names, links))

        helpers = [threading.Thread(target=helper, name=f"pp-find-{i}", daemon=True)
                   for i in range(self.workers)]
        for h in helpers:
            h.start()
        queued = set()                            # no folder twice (a `first` one is met again)
        count = 0

        def put(kind: int, depth: int, folder: str, slow: str) -> bool:
            nonlocal count
            k = os.path.normcase(folder)
            if k in queued:
                return False
            queued.add(k)
            tasks.put((kind, depth, count, folder, slow))
            count += 1
            return True

        under = os.path.normcase(self.root).rstrip("\\/") + os.sep
        for f in self.first:
            if (os.path.normcase(f) + os.sep).startswith(under) \
                    and os.path.normcase(f).rstrip("\\/") + os.sep != under:
                put(NEAR, 0, f, "")
        put(USUAL, 0, self.root, "")
        pending = count
        places = {_real(self.root)}               # where link folders lead: each once
        share = 0.0
        try:
            while pending:
                if self.stop is not None and self.stop():
                    return
                try:
                    kind, depth, folder, slow, subs, names, links = results.get(timeout=0.2)
                except queue.Empty:
                    continue
                pending -= 1
                if depth < MAX_DEPTH:
                    for s in subs:
                        pending += put(kind, depth + 1, s, slow)
                    for link in links:            # not back up the tree, not a second time
                        real = _real(link)
                        above = _real(folder) + os.sep
                        if real in places or above.startswith(real.rstrip("\\/") + os.sep):
                            continue
                        places.add(real)
                        pending += put(SLOW, depth + 1, link, link)
                self.slow_place = slow
                self.waiting = pending
                share = max(share, self.looked / float(self.looked + pending + 1))
                yield folder, names, min(share, 0.999)
                self.looked += 1
        finally:
            quit_now.set()
            for i in range(self.workers):
                tasks.put((-1, 0, -1 - i, "", ""))


def walk(root, keep: Callable[[str], bool], stop: Optional[Callable[[], bool]] = None,
         workers: int = WORKERS, first: Iterable = ()) -> Walk:
    """Walk(root, keep, stop, workers, first) - see there."""
    return Walk(root, keep, stop, workers, first)


# ------------------------------------------------------- the computer's own search list
def _run(cmd: List[str], text_in: Optional[str], timeout: float,
         stop: Optional[Callable[[], bool]] = None) -> Optional[str]:
    """A helper program's output, or None when it is not there, fails, takes longer than
    `timeout` s or stop() became true (it is ended then). No window is shown."""
    import time
    kw = {}
    if _IS_WIN:
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    try:
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             stdin=subprocess.DEVNULL if text_in is None else subprocess.PIPE,
                             **kw)
    except (OSError, ValueError):
        return None
    data = None if text_in is None else text_in.encode("ascii", "replace")
    end = time.monotonic() + timeout
    out = None
    try:
        while True:
            try:
                out, _err = p.communicate(input=data, timeout=0.25)
                break
            except subprocess.TimeoutExpired:
                data = None                       # it was handed over on the first try
                if time.monotonic() > end or (stop is not None and stop()):
                    p.kill()
                    p.communicate()
                    return None
    except (OSError, ValueError, subprocess.SubprocessError):
        try:
            p.kill()
        except OSError:
            pass
        return None
    if p.returncode != 0 or out is None:
        return None
    return out.decode("utf-8", "replace")


# one line, plain ASCII: it is typed into PowerShell's input (no script file, so the
# computer's rule about running script files does not matter)
_PS_ASK = (
    "$ErrorActionPreference = 'Stop'; "
    "[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false); "
    "$c = New-Object -ComObject ADODB.Connection; "
    "$c.Open(\"Provider=Search.CollatorDSO;Extended Properties='Application=Windows';\"); "
    "foreach ($q in @(__QUERIES__)) { $rs = $c.Execute($q); while (-not $rs.EOF) { "
    "[Console]::Out.WriteLine([string]$rs.Fields.Item(0).Value); $rs.MoveNext() } }\n\n")


def _ps_text(s: str) -> str:
    """A PowerShell expression for this text, in plain ASCII: 'abc'+[char]0x00B5+'m'."""
    parts, plain = [], []
    for unit in _utf16_units(s):
        if 32 <= unit < 127:
            ch = chr(unit)
            plain.append("''" if ch == "'" else ch)
        else:
            if plain:
                parts.append("'" + "".join(plain) + "'")
                plain = []
            parts.append(f"[char]0x{unit:04X}")
    if plain or not parts:
        parts.append("'" + "".join(plain) + "'")
    return "(" + "+".join(parts) + ")" if len(parts) > 1 else parts[0]


def _utf16_units(s: str) -> List[int]:
    raw = s.encode("utf-16-le", "surrogatepass")
    return [raw[i] | (raw[i + 1] << 8) for i in range(0, len(raw), 2)]


def _windows_queries(names: List[str], root: str) -> List[str]:
    scope = "file:" + root.replace("\\", "/").rstrip("/")
    out = []
    for i in range(0, len(names), ASK_BATCH):
        cond = " OR ".join("System.FileName = '" + n.replace("'", "''") + "'"
                           for n in names[i:i + ASK_BATCH])
        out.append("SELECT System.ItemPathDisplay FROM SystemIndex WHERE (" + cond
                   + ") AND SCOPE='" + scope.replace("'", "''") + "'")
    return out


def _ask_windows(names: List[str], root: str, timeout: float,
                 stop: Optional[Callable[[], bool]] = None) -> Optional[List[str]]:
    script = _PS_ASK.replace("__QUERIES__", ", ".join(_ps_text(q) for q in
                                                      _windows_queries(names, root)))
    exe = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32",
                       "WindowsPowerShell", "v1.0", "powershell.exe")
    out = _run([exe, "-NoProfile", "-NonInteractive", "-Command", "-"], script, timeout, stop)
    return None if out is None else [x.strip() for x in out.splitlines() if x.strip()]


def _ask_mac(names: List[str], root: str, timeout: float,
             stop: Optional[Callable[[], bool]] = None) -> Optional[List[str]]:
    import time
    out: List[str] = []
    end = time.monotonic() + timeout
    for i in range(0, len(names), ASK_BATCH):
        if stop is not None and stop():
            break
        left = end - time.monotonic()
        if left <= 0:
            break
        cond = " || ".join('kMDItemFSName == "' + n.replace("\\", "\\\\").replace('"', '\\"')
                           + '"c' for n in names[i:i + ASK_BATCH])
        got = _run(["/usr/bin/mdfind", "-onlyin", root, cond], None, min(left, 6.0), stop)
        if got is None:                           # Spotlight is off or busy: no more questions
            return out or None
        out += [x for x in got.splitlines() if x.strip()]
    return out


def ask_computer(names: Iterable[str], root, timeout: float = ASK_SECONDS,
                 stop: Optional[Callable[[], bool]] = None) -> List[str]:
    """Paths under `root` of files called like one of `names` that the computer's own
    search list knows - Windows Search, Spotlight on a Mac. Fast (a second or two), and
    never an error: [] when there is no such list, it is switched off, it does not cover
    the place, or it takes longer than `timeout` s. The answer is only a hint: a path in
    it was true when the list was last brought up to date, so check the file is there."""
    want = sorted({str(n) for n in names if n})
    if not want or len(want) > ASK_MAX_NAMES:
        return []
    root = plain_path(str(root))
    try:
        if _IS_WIN:
            got = _ask_windows(want, root, timeout, stop)
        elif _IS_MAC:
            got = _ask_mac(want, root, timeout, stop)
        else:
            got = None
    except Exception:                                              # noqa: BLE001
        got = None
    if not got:
        return []
    low = {n.lower() for n in want}
    under = os.path.normcase(os.path.abspath(root)).rstrip("\\/") + os.sep
    out, seen = [], set()
    for p in got:
        k = os.path.normcase(os.path.abspath(p))
        if k in seen or os.path.basename(p).lower() not in low:
            continue
        if not (k + os.sep).startswith(under) and not k.startswith(under):
            continue
        seen.add(k)
        out.append(p)
    return out
