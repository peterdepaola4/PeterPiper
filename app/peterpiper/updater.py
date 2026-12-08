"""
Check for updates (PeterPiper 1.2) - the ONLY place PeterPiper uses the network,
and only when you press "Check for updates" (4.3: or once a day, a quiet look for
a new version number - updatecheck.py).

What it sends: one HTTPS request to GitHub's public release list of this project
(api.github.com/repos/<owner>/PeterPiper/releases/latest), and - only when you
choose to update - the download of that release's file. No name, file, path or
result of yours is sent; the request carries only a generic User-Agent.

What it changes (4.4): PeterPiper updates itself in this folder. Your data is
never touched (profiles, settings, run lists, saved files, logs and results live
in "PeterPiper data" and next to your movies - outside the program folder). The
files that were replaced are kept in _update_backup.

- ONE program folder, "PeterPiper", for every version from 4.4 on, started with
  PeterPiper.bat (Windows) or PeterPiper.command (Mac). The release file keeps
  the version in its name (PeterPiperV<x.y>.zip - PeterPiper 4.0 - 4.3 look for
  exactly that name); the folder inside it is always "PeterPiper".
- An update (4.4.0 -> 4.4.1, 4.4 -> 4.5 ... any newer release):
    1. every new or changed file is unpacked into a staging folder and checked;
    2. every file that will be replaced or removed is copied to
       <program folder>/_update_backup/<old version>_<time>/;
    3. the files are moved into place, files the old release had and the new one
       no longer has are removed, and the two launchers come last.
  Until step 3 nothing of the program has changed. Step 3 only moves files; if
  it is stopped, the old version is put back or the next start finishes it
  (updatefinish.py says exactly how). The file permissions stored in the zip
  are kept (the Mac launcher stays double-clickable).
- Which files are removed: only those named in the OLD release's list
  (app/RELEASE_FILES.txt, written by build/build_zip.py) and not in the new
  release's list or zip. Never anything else: no file of yours, no shortcut, no
  folder such as _out, logs or _update_backup (PROTECTED), nothing outside the
  program folder.
- Packages: when the new release needs other Python packages, the launcher sees
  it at the next start (its stamp of the package list differs) and gets them
  into the same private Python - a few minutes, once.
- A release whose zip holds another folder name (not "PeterPiper"; none is
  planned) is unpacked into its own new folder next to this one, never over an
  existing folder. That is also what PeterPiper 4.0 - 4.3 do with a 4.4 zip: a
  new folder "PeterPiper" next to their PeterPiperV4.x, which 4.4 then offers to
  take in (absorb.py).
- A developer copy (a git checkout) is never changed.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional

from . import APP_TITLE, PROJECT_URL, __version__, platforms, updatefinish

API = "https://api.github.com/repos/{repo}/releases/latest"
TIMEOUT_S = 20
# 4.4: the program folder in the release zip and the two launchers carry no version
FOLDER = APP_TITLE                                  # "PeterPiper"
LAUNCHERS = (f"{FOLDER}.bat", f"{FOLDER}.command")
# the list of a release's files, written into the zip by build/build_zip.py
MANIFEST = "app/RELEASE_FILES.txt"
REQUIREMENTS = ("app/requirements.txt", "app/requirements-compatible.txt")
# The 4.4.0 and 4.5.0 zips carried two small stand-ins with these names (PeterPiper
# 4.3's own message after it unpacked a newer version says "Start it with
# PeterPiperV4.3.bat (Mac: .command) in that folder"); they only started the real
# launcher. 4.5.1: the zip has ONE start file per system and nothing named after an
# older version - the new folder looks the same whichever version a person comes
# from (1.1 ... 4.3; each of them opens that folder), and this program takes every
# older version in at its first start (absorb). What stays here: a stand-in still
# lying in a folder unpacked from one of those two zips is removed when the program
# starts (remove_stand_ins), and an update in place never writes one (plan).
STAND_INS = ("PeterPiperV4.3.bat", "PeterPiperV4.3.command")
STAND_IN_MARK = "stand-in-for-peterpiper"
# never written by an update, whatever a zip contains
PROTECTED = re.compile(r"(^|/)(_out|_work|_home|out|logs?|_update_backup|\.git|__pycache__)(/|$)"
                       r"|\.lnk$|\.pyc$", re.I)


# ------------------------------------------------------------------ versions
def parse_version(text: str) -> tuple:
    """'v1.10.2' / '1.1' -> (1, 10, 2) / (1, 1, 0)."""
    nums = [int(x) for x in re.findall(r"\d+", str(text))[:3]]
    return tuple(nums + [0] * (3 - len(nums)))


def is_newer(remote: str, local: str = __version__) -> bool:
    return parse_version(remote) > parse_version(local)


def repo() -> str:
    """'owner/name' from PROJECT_URL."""
    m = re.search(r"github\.com/([^/]+/[^/#?]+)", PROJECT_URL or "")
    return m.group(1).removesuffix(".git") if m else ""


# ------------------------------------------------------------------ network (only here)
_CTX = None


def _ssl_context():
    """The certificates to trust. On a Mac, Python may not find the system's
    certificates (python.org's Python brings none until its 'Install Certificates'
    step is run): there the ones macOS itself trusts are used as well (exported
    read-only with Apple's 'security' tool). Elsewhere: Python's default."""
    global _CTX
    if _CTX is not None:
        return _CTX
    import ssl
    ctx = ssl.create_default_context()
    if platforms.IS_MAC:
        try:
            import subprocess
            pem = subprocess.run(
                ["/usr/bin/security", "find-certificate", "-a", "-p",
                 "/System/Library/Keychains/SystemRootCertificates.keychain"],
                capture_output=True, text=True, timeout=20).stdout
            if "BEGIN CERTIFICATE" in pem:
                ctx.load_verify_locations(cadata=pem)
        except Exception:                                          # noqa: BLE001
            pass
    _CTX = ctx
    return ctx


def _get(url: str, accept: str = "application/vnd.github+json") -> bytes:
    import urllib.request
    req = urllib.request.Request(url, headers={"Accept": accept,
                                               "User-Agent": "PeterPiper-update-check"})
    with urllib.request.urlopen(req, timeout=TIMEOUT_S,              # noqa: S310 (https only)
                                context=_ssl_context()) as r:
        return r.read()


def fetch_latest() -> dict:
    """The newest release: {"version", "tag", "notes", "url", "assets": [{name, url, size}]}."""
    r = repo()
    if not r:
        raise RuntimeError("This copy of PeterPiper does not know its project page.")
    d = json.loads(_get(API.format(repo=r)).decode("utf-8"))
    return {"version": ".".join(map(str, parse_version(d.get("tag_name", "")))),
            "tag": d.get("tag_name", ""), "notes": d.get("body") or "",
            "url": d.get("html_url") or PROJECT_URL,
            "assets": [{"name": a.get("name", ""), "url": a.get("browser_download_url", ""),
                        "size": int(a.get("size") or 0)} for a in d.get("assets", [])]}


def download(url: str, dest: Path, size: int = 0,
             progress: Optional[Callable[[float, str], object]] = None) -> Path:
    """Stream a release file to dest (chunked); checks the size when GitHub gave one."""
    import urllib.request
    if not url.startswith("https://"):
        raise RuntimeError("Refusing a download that is not https.")
    req = urllib.request.Request(url, headers={"User-Agent": "PeterPiper-update-check"})
    done = 0
    with urllib.request.urlopen(req, timeout=TIMEOUT_S, context=_ssl_context()) as r,             open(dest, "wb") as f:                                   # noqa: S310
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            f.write(b)
            done += len(b)
            if progress and size:
                progress(min(0.99, done / size), f"Downloading... {done / 1e6:.0f} of "
                                                 f"{size / 1e6:.0f} MB\n{dest}")
            elif progress:                          # 1.2: no size known - a moving bar
                progress(None, f"Downloading... {done / 1e6:.0f} MB\n{dest}")
    if size and done != size:
        raise RuntimeError(f"The download is incomplete ({done} of {size} bytes).")
    return dest


# ------------------------------------------------------------------ this installation
def program_folder() -> Path:
    """The folder holding PeterPiper.bat / PeterPiper.command and app/ (a zip install)."""
    return Path(__file__).resolve().parents[2]


def launcher_name(sysn: Optional[str] = None) -> str:
    """The file that starts PeterPiper on this system (the same zip holds both).
    4.4: PeterPiper.bat / PeterPiper.command - no version in the name."""
    return LAUNCHERS[1] if platforms._mac(sysn) else LAUNCHERS[0]


def kind_of_install(folder: Optional[Path] = None) -> str:
    """'developer' (git checkout) | 'zip' (the release zip, Windows or Mac) |
    'unknown'. A zip install has app/peterpiper and a launcher: PeterPiper.bat /
    .command (4.4), or PeterPiperV<x.y>.bat / .command (4.0 - 4.3)."""
    f = folder or program_folder()
    if (f / ".git").exists():
        return "developer"
    if (f / "app" / "peterpiper").is_dir() and (
            any((f / n).is_file() for n in LAUNCHERS)
            or any(f.glob("PeterPiperV*.bat")) or any(f.glob("PeterPiperV*.command"))):
        return "zip"
    return "unknown"


def _the_zip(names: List[dict]) -> Optional[dict]:
    return next((a for a in names if re.fullmatch(r"PeterPiperV[\d.]+\.zip", a["name"])), None)


def pick_asset(rel: dict, kind: str = "zip", machine: Optional[str] = None) -> Optional[dict]:
    """The release file for this install: the ONE zip for Windows and Mac (4.3:
    the only download - other files a release may carry, such as the .dmg files
    of 4.0 - 4.2, are never taken). kind / machine are no longer used."""
    return _the_zip(rel.get("assets", []))


# ------------------------------------------------------------------ applying a zip
def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def read_zip(zpath: Path) -> tuple:
    """(top folder name, {relative path: ZipInfo}) of a release zip; refuses unsafe paths."""
    z = zipfile.ZipFile(zpath)
    bad = z.testzip()
    if bad:
        raise RuntimeError(f"The downloaded file is damaged ({bad}).")
    tops, files = set(), {}
    for zi in z.infolist():
        name = zi.filename.replace("\\", "/")
        parts = name.split("/")
        if name.startswith("/") or ".." in parts or ":" in parts[0]:
            raise RuntimeError(f"Unsafe path in the update: {name}")
        tops.add(parts[0])
        if not zi.is_dir() and len(parts) > 1:
            files["/".join(parts[1:])] = zi
    if len(tops) != 1:
        raise RuntimeError("The update has an unexpected layout.")
    return tops.pop(), files


def read_manifest(text: str) -> List[str]:
    """The relative paths named in a release's list of files (one per line; lines
    starting with # are notes). Unsafe lines (absolute, '..', a drive) are left out."""
    out = []
    for line in str(text).splitlines():
        rel = line.strip().replace("\\", "/")
        if not rel or rel.startswith("#"):
            continue
        parts = rel.split("/")
        if rel.startswith("/") or ".." in parts or "" in parts or ":" in rel:
            continue
        out.append(rel)
    return out


def _removed(z: zipfile.ZipFile, files: dict, folder: Path) -> List[str]:
    """Files of the installed release that the new release no longer has: named
    in the OLD list (in the folder), not in the NEW list (in the zip) and not in
    the zip itself. Without both lists nothing is ever removed."""
    old_list = folder / MANIFEST
    if MANIFEST not in files or not old_list.is_file():
        return []
    try:
        old = read_manifest(old_list.read_text(encoding="utf-8", errors="replace"))
        new = set(read_manifest(z.read(files[MANIFEST]).decode("utf-8", "replace")))
    except (OSError, KeyError):
        return []
    out = []
    for rel in old:
        if rel in new or rel in files or PROTECTED.search(rel):
            continue
        dst = updatefinish.inside(folder, rel)
        if dst is not None and dst.is_file():
            out.append(rel)
    return sorted(set(out))


def plan(zpath: Path, folder: Path) -> dict:
    """What an update from this zip would do: {"mode": "in_place" | "new_folder",
    "top", "changed": [...], "new": [...], "removed": [...], "packages": bool, "why"}.
    4.4: in place whenever the zip holds the folder "PeterPiper" (or this folder's
    own name); "packages" says that the package lists differ - the launcher then
    gets the new packages at the next start."""
    top, files = read_zip(zpath)
    z = zipfile.ZipFile(zpath)
    same_folder = top == folder.name or top == FOLDER
    changed, new = [], []
    for rel, zi in files.items():
        if PROTECTED.search(rel):
            continue
        if same_folder and rel in STAND_INS:
            continue                    # a 4.4.0 / 4.5.0 zip's stand-ins: never written
        local = folder / rel
        if not local.exists():
            new.append(rel)
        elif hashlib.sha256(z.read(zi)).hexdigest() != _sha(local):
            changed.append(rel)
    packages = any(r in changed or r in new for r in REQUIREMENTS)
    if same_folder:
        return {"mode": "in_place", "top": top, "changed": sorted(changed), "new": sorted(new),
                "removed": _removed(z, files, folder), "packages": packages, "why": ""}
    return {"mode": "new_folder", "top": top, "changed": sorted(changed), "new": sorted(new),
            "removed": [], "packages": packages, "why": "its program folder is new"}


def remove_stand_ins(folder: Optional[Path] = None) -> List[str]:
    """Remove the stand-in launchers (STAND_INS: the 4.4.0 and 4.5.0 zips had them)
    from a zip install. Only a file that is such a stand-in (its own
    mark is in it) is removed; a developer copy is never changed. Best effort;
    returns the names removed."""
    out: List[str] = []
    try:
        f = Path(folder) if folder is not None else program_folder()
        if kind_of_install(f) != "zip" or not any((f / n).is_file() for n in LAUNCHERS):
            return out
        for name in STAND_INS:
            p = f / name
            try:
                if (p.is_file() and p.stat().st_size < 4096
                        and STAND_IN_MARK in p.read_text(encoding="utf-8", errors="replace")):
                    p.unlink()
                    out.append(name)
            except OSError:
                continue
    except Exception:                                              # noqa: BLE001
        pass
    return out


# ------------------------------------------------------------- start again by itself
_restart_from: Optional[Path] = None


def ask_restart(folder: Path) -> None:
    """After an update: when this program has ended, start the launcher of `folder`
    (app.main does it as its very last step - the packages cannot be changed while
    this program still uses them)."""
    global _restart_from
    _restart_from = Path(folder)


def restart_asked() -> Optional[Path]:
    return _restart_from


def start_launcher(folder: Path) -> bool:
    """Start the launcher of a program folder in its own window (Windows:
    PeterPiper.bat, Mac: PeterPiper.command in Terminal). It installs what is new and
    opens the start window. False when it could not be started.
    PETERPIPER_NO_RESTART=1 (tests): nothing is started."""
    if str(os.environ.get("PETERPIPER_NO_RESTART", "")).strip() not in ("", "0"):
        return False
    try:
        launcher = Path(folder) / LAUNCHERS[1 if platforms._mac(None) else 0]
        if not launcher.is_file():
            return False
        return bool(platforms.open_path(launcher))    # as a double-click on it
    except Exception:                                              # noqa: BLE001
        return False


def restart_if_asked() -> bool:
    """app.main's last step: start the updated program, once."""
    global _restart_from
    folder, _restart_from = _restart_from, None
    return start_launcher(folder) if folder is not None else False


def _is_launcher(rel: str) -> bool:
    return "/" not in rel and rel.lower().endswith((".bat", ".command"))


def apply_in_place(zpath: Path, folder: Path, p: dict,
                   _hook: Optional[Callable[[str], object]] = None) -> dict:
    """Update the program folder from the zip, as planned by plan(): backups first,
    the launchers last (the order and what a stop in the middle leaves: see the
    top of this file and updatefinish.py). Returns {"replaced": [...], "removed":
    [...], "backup": folder or ""}."""
    folder = Path(folder)
    _top, files = read_zip(zpath)
    z = zipfile.ZipFile(zpath)
    if updatefinish.journal_path(folder).exists():
        raise RuntimeError("An earlier update of this folder has not finished. Close "
                           "PeterPiper, start it again, then update.")

    def usable(rel: str) -> bool:
        return not PROTECTED.search(rel) and updatefinish.inside(folder, rel) is not None

    put = [rel for rel in list(p["changed"]) + list(p["new"]) if rel in files and usable(rel)]
    remove = [rel for rel in p.get("removed", []) if rel not in files and usable(rel)
              and (folder / rel).is_file()]
    if not put and not remove:
        return {"replaced": [], "removed": [], "backup": ""}
    last = ([r for r in put if r == MANIFEST] + sorted(r for r in put if _is_launcher(r)))
    first = [r for r in put if r not in last]
    name = f"{__version__}_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}"
    backup = folder / updatefinish.BACKUP_DIR / name
    staging = folder / updatefinish.BACKUP_DIR / (name + ".new")
    sums = {}
    try:
        # 1. every new file, complete and checked, in the staging folder
        for rel in put:
            data = z.read(files[rel])                  # (checks the zip's own checksum)
            sums[rel] = hashlib.sha256(data).hexdigest()
            tmp = staging / rel
            tmp.parent.mkdir(parents=True, exist_ok=True)
            with open(tmp, "wb") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            if tmp.stat().st_size != files[rel].file_size:
                raise RuntimeError(f"{rel} was not written completely.")
            dst = folder / rel
            _set_mode(tmp, files[rel], dst.stat().st_mode if dst.exists() else None)
        # 2. a copy of every file that will be replaced or removed
        for rel in put + remove:
            dst = folder / rel
            if dst.is_file():
                b = backup / rel
                b.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(dst, b)
        # 3. the list of what is left to do (from here the next start can finish it)
        jp = updatefinish.journal_path(folder)
        jp.parent.mkdir(parents=True, exist_ok=True)
        tmp = jp.with_name(jp.name + ".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"from": __version__, "backup": name, "staging": name + ".new",
                       "put": first, "new": [r for r in put if not (folder / r).exists()],
                       "remove": remove, "last": last, "sha": sums}, f, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, jp)
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)     # nothing of the program was changed
        raise
    # 4. move everything into place - the launchers last (puts the old version
    #    back and raises if a file cannot be replaced)
    updatefinish.finish(folder, _hook)
    return {"replaced": first + last, "removed": remove,
            "backup": str(backup) if backup.exists() else ""}


def zip_mode(zi: zipfile.ZipInfo) -> int:
    """The unix permission bits stored in a zip entry (0 when it has none)."""
    return (zi.external_attr >> 16) & 0o777 if zi.create_system == 3 else 0


def _set_mode(path: Path, zi: zipfile.ZipInfo, old_mode: Optional[int] = None) -> None:
    """4.0 (Mac): keep a file runnable - the zip's permission bits (0755 for the
    .command launcher), else the replaced file's own. Nothing to do on Windows."""
    if platforms.IS_WIN:
        return
    mode = zip_mode(zi) or (old_mode & 0o777 if old_mode else 0)
    if mode:
        try:
            os.chmod(path, mode)
        except OSError:
            pass


def unpack_new_folder(zpath: Path, folder: Path) -> Path:
    """Unpack into <parent of this folder>/<zip's top folder>; never over an existing one.
    (Only for a release whose folder is not "PeterPiper" - see the top of this file.)"""
    top, files = read_zip(zpath)
    dest = folder.parent / top
    if dest.exists():
        raise RuntimeError(f"A folder named {top} is already next to this one: {dest}. "
                           "Start PeterPiper from there, or move it away first.")
    tmp = Path(tempfile.mkdtemp(prefix="pp-update-", dir=folder.parent))
    try:
        zipfile.ZipFile(zpath).extractall(tmp)
        for rel, zi in files.items():                  # 4.0: Python's unzip drops them
            _set_mode(tmp / top / rel, zi)
        os.replace(tmp / top, dest)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return dest
