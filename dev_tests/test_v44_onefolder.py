"""
Developer test (not shipped): PeterPiper 4.4 - ONE program folder, updated in place.

    python dev_tests/test_v44_onefolder.py

From 4.4 on the zip (PeterPiperV<x.y>.zip) holds the folder "PeterPiper" with
PeterPiper.bat / PeterPiper.command, the packages live in ~/.PeterPiper, and
PeterPiper updates itself in that folder (app/peterpiper/updater.py,
updatefinish.py). No network, no real shortcut, no package is installed, the
program is never opened; everything is written under <repo>/_out/v44_onefolder.

A) the zip from build/build_zip.py: file name PeterPiperV<x.y>.zip, top folder
   PeterPiper/, both launchers (.command 0755 and LF, .bat CRLF), the list of the
   release's files (app/RELEASE_FILES.txt) names exactly the zip's files.
B) names: kind_of_install knows PeterPiper.bat / .command and the old
   PeterPiperV<x.y> names; the release file that is taken.
C) an update in place, old made-up release -> new made-up zip: changed files
   replaced, new ones added, files the new release no longer has removed (only
   those of the OLD list), every replaced / removed file in _update_backup,
   protected paths and unknown files untouched, nothing outside the folder, the
   .command executable, the order (launchers last), a second run changes nothing.
D) an update that stops half-way: a file that cannot be replaced (made-up error
   and a really locked file) -> the old version is put back, complete; a stop
   that cannot run any code (as when the computer goes off) -> the next start
   finishes the update, or puts the old version back; a problem while preparing
   -> nothing was changed.
E) a developer copy (git) is never changed.
F) what the REAL PeterPiper 4.3 does with a 4.4 zip (its own updater.py, read
   only, in a separate Python): a new folder "PeterPiper" next to PeterPiperV4.3;
   4.4 then finds that 4.3 folder to take in. SKIPPED where the 4.3 folder is not
   on this computer.
G) the launchers' package stamp. Run for real: PeterPiper.bat in cmd.exe (Windows
   only; no Python on its PATH, so it can install nothing) and PeterPiper.command
   in bash with a stand-in "python" (a small script that installs nothing).
   Everything else about the launchers is checked in their text (static) - each
   such check says so.
H) the words: the update window, updater.py and both launchers say what happens.
"""
from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
OUT = REPO / "_out" / "v44_onefolder"
shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir(parents=True)
os.environ.setdefault("PETERPIPER_HOME", str(OUT / "home"))
sys.path.insert(0, str(REPO / "app"))

import peterpiper                                                     # noqa: E402
from peterpiper import absorb as A                                    # noqa: E402
from peterpiper import updatefinish as UF                             # noqa: E402
from peterpiper import updater as U                                   # noqa: E402

WIN = sys.platform == "win32"
BAT = REPO / "PeterPiper.bat"
CMD = REPO / "PeterPiper.command"
XY = ".".join(peterpiper.__version__.split(".")[:2])
OLD43 = Path("C:/CLAUDE_C/PeterPiperV4.3/app")      # the real 4.3 program (read only), part F
N = [0]
FAILS = []
BUILT = {}


def ok(name, cond, extra=""):
    if cond:
        N[0] += 1
    else:
        FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra else ""), flush=True)


def mk(p: Path, data=b"x\n") -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
    return p


def snapshot(folder: Path) -> dict:
    return {p.relative_to(folder).as_posix(): p.read_bytes()
            for p in sorted(folder.rglob("*")) if p.is_file()}


# ===================================================================== A
def part_a():
    spec = importlib.util.spec_from_file_location("build_zip", REPO / "build" / "build_zip.py")
    bz = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bz)
    tracked = bz.git_tracked() or set()
    if "PeterPiper.command" not in tracked or "PeterPiper.bat" not in tracked:
        print("SKIP A (the launchers are not in git yet: git mv / git add them first)")
        return
    with contextlib.redirect_stdout(io.StringIO()):
        z = bz.build(OUT / "zip", force=True)
    BUILT["zip"] = z
    with zipfile.ZipFile(z) as zz:
        names = zz.namelist()
        files = [n for n in names if not n.endswith("/")]
        ci = zz.getinfo("PeterPiper/PeterPiper.command")
        cmd, bat = zz.read(ci), zz.read("PeterPiper/PeterPiper.bat")
        listed = U.read_manifest(zz.read("PeterPiper/" + U.MANIFEST).decode("utf-8"))
    ok("A the release file is PeterPiperV<x.y>.zip (what 4.0 - 4.3 look for), x.y = this version",
       re.fullmatch(r"PeterPiperV\d+\.\d+\.zip", z.name) is not None
       and z.name == f"PeterPiperV{XY}.zip" and U._the_zip([{"name": z.name}]) is not None, z.name)
    ok("A one top folder, 'PeterPiper/' - no version",
       all(n.startswith("PeterPiper/") for n in names) and bz.app_name() == "PeterPiper"
       and U.FOLDER == "PeterPiper")
    ok("A both launchers, PeterPiper.bat and PeterPiper.command; with a version only 4.3's two "
       "stand-ins (part I)",
       "PeterPiper/PeterPiper.bat" in names and "PeterPiper/PeterPiper.command" in names
       and sorted(n.split("/")[-1] for n in files
                  if re.search(r"PeterPiperV[\d.]+\.(bat|command)$", n)) == sorted(U.STAND_INS))
    ok("A the .command is executable in the zip (0755, unix) and LF only; the .bat is CRLF",
       ci.create_system == 3 and (ci.external_attr >> 16) & 0o777 == 0o755 and b"\r" not in cmd
       and cmd.startswith(b"#!/bin/bash\n") and bat.count(b"\r\n") == bat.count(b"\n") > 0,
       oct(ci.external_attr >> 16))
    inzip = sorted(n[len("PeterPiper/"):] for n in files)
    ok("A app/RELEASE_FILES.txt is in the zip and names exactly the zip's files (itself too)",
       sorted(listed) == inzip and U.MANIFEST in listed and len(listed) == len(set(listed)),
       f"{len(listed)} listed, {len(inzip)} in the zip")
    ok("A ... it is made by the build: not a file of the repository, never shipped from disk",
       U.MANIFEST not in tracked and bz.MANIFEST == U.MANIFEST
       and U.MANIFEST not in bz.files_to_ship())
    ok("A the new program files are in the zip (updatefinish.py; add new files to git before "
       "building)", "PeterPiper/app/peterpiper/updatefinish.py" in names
       and "PeterPiper/app/peterpiper/updater.py" in names)


# ===================================================================== B
def part_b():
    new = OUT / "kinds" / "PeterPiper"
    mk(new / "app" / "peterpiper" / "__init__.py")
    mk(new / "PeterPiper.bat")
    mac = OUT / "kinds" / "mac" / "PeterPiper"
    mk(mac / "app" / "peterpiper" / "__init__.py")
    mk(mac / "PeterPiper.command")
    old = OUT / "kinds" / "PeterPiperV4.3"
    mk(old / "app" / "peterpiper" / "__init__.py")
    mk(old / "PeterPiperV4.3.bat")
    oldmac = OUT / "kinds" / "PeterPiperV4.2"
    mk(oldmac / "app" / "peterpiper" / "__init__.py")
    mk(oldmac / "PeterPiperV4.2.command")
    bare = OUT / "kinds" / "bare"
    mk(bare / "app" / "peterpiper" / "__init__.py")
    ok("B kind_of_install: PeterPiper.bat or PeterPiper.command (4.4) = a zip install",
       U.kind_of_install(new) == "zip" and U.kind_of_install(mac) == "zip")
    ok("B ... the old names PeterPiperV<x.y>.bat / .command (4.0 - 4.3) too; no launcher = unknown",
       U.kind_of_install(old) == "zip" and U.kind_of_install(oldmac) == "zip"
       and U.kind_of_install(bare) == "unknown")
    ok("B the launcher's name per system has no version",
       U.launcher_name("win32") == "PeterPiper.bat"
       and U.launcher_name("darwin") == "PeterPiper.command"
       and U.LAUNCHERS == ("PeterPiper.bat", "PeterPiper.command"))
    rel = {"assets": [{"name": "PeterPiper.zip"}, {"name": "Source code.zip"},
                      {"name": "PeterPiperV4.4.zip"}]}
    ok("B the release file taken is PeterPiperV<x.y>.zip (the same name 4.0 - 4.3 look for)",
       U.pick_asset(rel)["name"] == "PeterPiperV4.4.zip"
       and U.pick_asset({"assets": rel["assets"][:2]}) is None)
    ok("B this repository: PeterPiper.bat / PeterPiper.command; with a version only 4.3's two "
       "stand-ins",
       BAT.is_file() and CMD.is_file()
       and sorted(f.name for f in list(REPO.glob("PeterPiperV*.bat"))
                  + list(REPO.glob("PeterPiperV*.command"))) == sorted(U.STAND_INS))
    try:
        mode = subprocess.run(["git", "-C", str(REPO), "ls-files", "-s", "PeterPiper.command"],
                              capture_output=True, text=True).stdout.split(" ")[0]
    except OSError:
        mode = ""
    raw = CMD.read_bytes()
    ok("B the renamed .command: executable in git (100755), LF only; the .bat CRLF only",
       mode == "100755" and b"\r" not in raw and raw.startswith(b"#!/bin/bash\n")
       and BAT.read_bytes().count(b"\r\n") == BAT.read_bytes().count(b"\n") > 0, mode)


# ===================================================================== C / D: made-up releases
OLD_REL = {
    "PeterPiper.bat": b"@echo off\r\necho old launcher\r\n",
    "PeterPiper.command": b"#!/bin/bash\necho old launcher\n",
    "READ ME.txt": b"read me 1\n",
    "app/PeterPiper.py": b"print('old')\n",
    "app/requirements.txt": b"numpy==1\n",
    "app/requirements-compatible.txt": b"numpy>=1\n",
    "app/peterpiper/__init__.py": b"__version__ = '9.0.0'\n",
    "app/peterpiper/a.py": b"A old\n",
    "app/peterpiper/same.py": b"same in both\n",
    "app/peterpiper/gone.py": b"no longer in the new release\n",
    "app/peterpiper/olddir/x.py": b"a whole folder that is gone\n",
    "app/peterpiper/sub/locked.py": b"L old\n",
    "docs/old guide.txt": b"gone too\n",
}
NEW_REL = {
    "PeterPiper.bat": b"@echo off\r\necho NEW launcher\r\n",
    "PeterPiper.command": b"#!/bin/bash\necho NEW launcher\n",
    "READ ME.txt": b"read me 2\n",
    "app/PeterPiper.py": b"print('new')\n",
    "app/requirements.txt": b"numpy==2\n",
    "app/requirements-compatible.txt": b"numpy>=1\n",
    "app/peterpiper/__init__.py": b"__version__ = '9.1.0'\n",
    "app/peterpiper/a.py": b"A new\n",
    "app/peterpiper/same.py": b"same in both\n",
    "app/peterpiper/b.py": b"B is new\n",
    "app/peterpiper/newdir/n.py": b"a new folder\n",
    "app/peterpiper/sub/locked.py": b"L new\n",
}
# what is in the folder but belongs to the user or is protected: never touched
OWN = {
    "my notes.txt": b"not a program file\n",
    "app/peterpiper/mine.py": b"an unknown file inside app\n",
    "app/peterpiper/olddir/my own.txt": b"an unknown file in a folder the new release drops\n",
    "PeterPiper.lnk": b"shortcut",
    "_out/mine.txt": b"my output\n",
    "logs/run.log": b"a log\n",
    "_update_backup/earlier/keep.txt": b"an earlier backup\n",
    "app/peterpiper/__pycache__/a.cpython-311.pyc": b"cache",
}
CHANGED = sorted(k for k in NEW_REL if k in OLD_REL and NEW_REL[k] != OLD_REL[k])
ADDED = sorted(k for k in NEW_REL if k not in OLD_REL)
DROPPED = sorted(k for k in OLD_REL if k not in NEW_REL)


def manifest(files, extra=()) -> bytes:
    return ("# made-up release\n" + "\n".join(sorted(set(files) | {U.MANIFEST}) + list(extra))
            + "\n").encode("utf-8")


def make_old(folder: Path, evil=True) -> Path:
    """A made-up installed older release with the user's own files next to it. Its
    list of files also names things an update must never remove (evil)."""
    for rel, data in {**OLD_REL, **OWN}.items():
        mk(folder / rel, data)
    extra = (["logs/run.log", "_out/mine.txt", "PeterPiper.lnk", "../outside.txt",
              "/abs.txt", "C:/abs.txt", "_update_backup/earlier/keep.txt"] if evil else [])
    mk(folder / U.MANIFEST, manifest(OLD_REL, extra))
    mk(folder.parent / "outside.txt", b"outside the program folder\n")
    if not WIN:
        os.chmod(folder / "PeterPiper.command", 0o644)       # the zip's 0755 must win
    return folder


def make_new_zip(path: Path, with_manifest=True, top="PeterPiper") -> Path:
    files = dict(NEW_REL)
    if with_manifest:
        files[U.MANIFEST] = manifest(NEW_REL)
    files["_out/evil.txt"] = b"a protected path in a zip is never written\n"
    files["logs/evil.log"] = b"x\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for rel, data in sorted(files.items()):
            zi = zipfile.ZipInfo(f"{top}/{rel}", date_time=(2026, 1, 2, 3, 4, 6))
            zi.create_system = 3
            zi.external_attr = (0o100755 if rel.endswith(".command") else 0o100644) << 16
            zi.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(zi, data)
    return path


def is_release(folder: Path, rel: dict, with_manifest=True) -> list:
    """What differs from the made-up release `rel` in the folder ([] = it is that
    release, complete: every program file, the launchers, the list of files)."""
    bad = []
    for name, data in rel.items():
        p = folder / name
        if not p.is_file() or p.read_bytes() != data:
            bad.append(name)
    if with_manifest and (folder / U.MANIFEST).read_bytes() != manifest(rel):
        bad.append(U.MANIFEST)
    return bad


def own_untouched(folder: Path) -> list:
    bad = [n for n, d in OWN.items() if not (folder / n).is_file() or (folder / n).read_bytes() != d]
    if (folder.parent / "outside.txt").read_bytes() != b"outside the program folder\n":
        bad.append("../outside.txt")
    if (folder / "_out" / "evil.txt").exists() or (folder / "logs" / "evil.log").exists():
        bad.append("a protected path from the zip was written")
    return bad


def no_leftovers(folder: Path) -> bool:
    b = folder / "_update_backup"
    return (not UF.journal_path(folder).exists() and not list(b.glob("*.new"))
            and not list(folder.rglob("*.update-tmp")) and not list(b.glob("*.tmp")))


def part_c():
    folder = make_old(OUT / "c" / "PeterPiper")
    zp = make_new_zip(OUT / "c" / "PeterPiperV9.1.zip")
    before = snapshot(folder)
    p = U.plan(zp, folder)
    ok("C a zip with the folder 'PeterPiper' -> in place, whatever the versions and although "
       "the package list differs", p["mode"] == "in_place" and p["top"] == "PeterPiper"
       and p["packages"] is True and p["why"] == "", str({k: p[k] for k in ("mode", "packages")}))
    ok("C the plan: exactly the changed files, the new files and the files to remove",
       p["changed"] == sorted(CHANGED + [U.MANIFEST]) and p["new"] == ADDED
       and p["removed"] == DROPPED,
       f"changed {p['changed']} new {p['new']} removed {p['removed']}")
    ok("C ... planning changes nothing", snapshot(folder) == before)
    renamed = make_old(OUT / "c" / "moved" / "PeterPiper (lab copy)")
    ok("C the folder may have been renamed by the user: still in place",
       U.plan(zp, renamed)["mode"] == "in_place")
    other = make_new_zip(OUT / "c" / "other.zip", top="SomethingElse")
    po = U.plan(other, folder)
    ok("C a zip with another folder name is never applied in place (new folder, nothing removed)",
       po["mode"] == "new_folder" and po["removed"] == [], str(po["mode"]))

    seen = []
    state = {}

    def hook(rel):
        if not seen:                       # before the first program file is touched
            state["program"] = is_release(folder, OLD_REL, with_manifest=False)
            j = json.loads(UF.journal_path(folder).read_text(encoding="utf-8"))
            bk = folder / "_update_backup" / j["backup"]
            st = folder / "_update_backup" / j["staging"]
            state["backup"] = sorted(q.relative_to(bk).as_posix() for q in bk.rglob("*")
                                     if q.is_file())
            state["staged"] = {q.relative_to(st).as_posix(): q.read_bytes()
                               for q in st.rglob("*") if q.is_file()}
        seen.append(rel)

    r = U.apply_in_place(zp, folder, p, _hook=hook)
    ok("C before the first file is touched: every new file is staged (complete), every file "
       "that will be replaced or removed is already in the backup, the program is still the "
       "old one", state.get("program") == []
       and state.get("backup") == sorted(CHANGED + DROPPED + [U.MANIFEST])
       and state.get("staged") == {k: (manifest(NEW_REL) if k == U.MANIFEST else NEW_REL[k])
                                   for k in CHANGED + ADDED + [U.MANIFEST]},
       f"program {state.get('program')} backup {state.get('backup')}")
    last3 = seen[-3:]
    first_drop = min(seen.index(d) for d in DROPPED)
    ok("C the order: program files, then the removals, then the list of files, then the "
       "launchers last (PeterPiper.bat, PeterPiper.command)",
       last3 == [U.MANIFEST, "PeterPiper.bat", "PeterPiper.command"]
       and all(seen.index(d) > seen.index(x) for d in DROPPED
               for x in CHANGED + ADDED if x not in last3)
       and first_drop < seen.index(U.MANIFEST), str(seen))
    ok("C changed files replaced, new files added: the folder is the new release",
       is_release(folder, NEW_REL) == [] and sorted(r["replaced"]) == sorted(
           CHANGED + ADDED + [U.MANIFEST]), str(is_release(folder, NEW_REL)))
    ok("C the files the new release no longer has are gone (and a folder they leave empty)",
       r["removed"] == DROPPED and not any((folder / d).exists() for d in DROPPED)
       and not (folder / "docs").exists(), str(r["removed"]))
    bk = Path(r["backup"])
    got = {q.relative_to(bk).as_posix(): q.read_bytes() for q in bk.rglob("*") if q.is_file()}
    want = {k: OLD_REL[k] for k in CHANGED + DROPPED}
    want[U.MANIFEST] = before[U.MANIFEST]
    ok("C every replaced and every removed file is in _update_backup/<old version>_<time>, "
       "with its old content - and nothing else is", got == want
       and bk.parent == folder / "_update_backup"
       and bk.name.startswith(peterpiper.__version__ + "_"), str(sorted(set(got) ^ set(want))))
    ok("C protected paths (shortcut, _out, logs, an earlier backup, __pycache__) and unknown "
       "files (also inside app/, also in a folder the new release drops) are untouched; "
       "nothing outside the program folder; protected paths in the zip are not written",
       own_untouched(folder) == [], str(own_untouched(folder)))
    ok("C an old list that names protected or outside paths cannot make the update remove them",
       (folder / "logs" / "run.log").is_file() and (folder / "PeterPiper.lnk").is_file()
       and (folder.parent / "outside.txt").is_file()
       and not any(x in p["removed"] for x in ("logs/run.log", "_out/mine.txt", "PeterPiper.lnk")))
    if WIN:
        zi = zipfile.ZipFile(zp).getinfo("PeterPiper/PeterPiper.command")
        ok("C the .command: the zip entry carries 0755 and that is what the update applies "
           "(Windows has no such bit: applied for real on a Mac / Linux only)",
           U.zip_mode(zi) == 0o755 and (folder / "PeterPiper.command").read_bytes()
           == NEW_REL["PeterPiper.command"])
    else:
        ok("C the .command is executable after the update (0755 from the zip; it was 0644)",
           stat.S_IMODE((folder / "PeterPiper.command").stat().st_mode) == 0o755
           and os.access(folder / "PeterPiper.command", os.X_OK))
    ok("C nothing is left behind: no staging folder, no to-do list, no temporary file",
       no_leftovers(folder))
    after = snapshot(folder)
    p2 = U.plan(zp, folder)
    r2 = U.apply_in_place(zp, folder, p2)
    ok("C a second run finds nothing to do and changes nothing (no new backup either)",
       p2["changed"] == [] and p2["new"] == [] and p2["removed"] == [] and p2["packages"] is False
       and r2 == {"replaced": [], "removed": [], "backup": ""} and snapshot(folder) == after,
       str(p2))

    # without the lists nothing is ever removed
    f2 = make_old(OUT / "c2" / "PeterPiper")
    z2 = make_new_zip(OUT / "c2" / "no_list.zip", with_manifest=False)
    p3 = U.plan(z2, f2)
    U.apply_in_place(z2, f2, p3)
    ok("C a new release without a list of files: nothing is removed (old files stay)",
       p3["removed"] == [] and all((f2 / d).is_file() for d in DROPPED)
       and is_release(f2, NEW_REL, with_manifest=False) == [])
    f3 = make_old(OUT / "c3" / "PeterPiper")
    (f3 / U.MANIFEST).unlink()
    z3 = make_new_zip(OUT / "c3" / "new.zip")
    p4 = U.plan(z3, f3)
    ok("C an installed release without a list of files (4.3 and older): nothing is removed",
       p4["removed"] == [] and p4["mode"] == "in_place")
    ok("C the list of files: unsafe lines are never read as files",
       U.read_manifest("a/b.py\n# note\n\n../x\n/abs\nC:/x\nd\\e.py\na//b\n")
       == ["a/b.py", "d/e.py"])


# ===================================================================== D
class PowerCut(BaseException):
    """Stops an update where no 'except Exception' can tidy up - as when the
    computer goes off."""


def part_d():
    # D1: a file cannot be replaced (a made-up error in the middle of the moves)
    folder = make_old(OUT / "d1" / "PeterPiper")
    zp = make_new_zip(OUT / "d1" / "new.zip")
    before = snapshot(folder)
    p = U.plan(zp, folder)
    moved = []

    def fail_mid(rel):
        if len(moved) == 4:
            raise PermissionError(13, "made-up: the file is in use", rel)
        moved.append(rel)

    try:
        U.apply_in_place(zp, folder, p, _hook=fail_mid)
        err = ""
    except RuntimeError as exc:
        err = str(exc)
    after = snapshot(folder)
    extra = sorted(set(after) - set(before))
    ok("D1 a file that cannot be replaced after 4 were moved: the update stops with a plain "
       "message", "could not be replaced" in err and "put back" in err and len(moved) == 4, err)
    ok("D1 ... and leaves the OLD release, complete: every program file, both launchers and "
       "the list of files are byte for byte as before",
       all(after.get(k) == v for k, v in before.items()) and is_release(folder, OLD_REL,
                                                                        False) == [],
       str([k for k, v in before.items() if after.get(k) != v]))
    ok("D1 ... the only new things are the copies in _update_backup; no staging folder, no "
       "to-do list, no file the new release would have added",
       all(e.startswith("_update_backup/") for e in extra) and no_leftovers(folder)
       and not any((folder / a).exists() for a in ADDED) and own_untouched(folder) == [],
       str(extra[:4]))
    p_again = U.plan(zp, folder)
    r_again = U.apply_in_place(zp, folder, p_again)
    ok("D1 ... and the update can simply be done again afterwards",
       is_release(folder, NEW_REL) == [] and sorted(r_again["removed"]) == DROPPED)

    # D2: a target file that really cannot be replaced
    folder = make_old(OUT / "d2" / "PeterPiper")
    zp = make_new_zip(OUT / "d2" / "new.zip")
    before = snapshot(folder)
    p = U.plan(zp, folder)
    target = folder / "app" / "peterpiper" / "sub" / "locked.py"
    held = None
    if WIN:
        held = open(target, "rb")                     # Windows: an open file cannot be replaced
    else:
        os.chmod(target.parent, 0o555)                # elsewhere: a folder without write access
    t0 = time.time()
    try:
        U.apply_in_place(zp, folder, p)
        err = ""
    except RuntimeError as exc:
        err = str(exc)
    finally:
        if held is not None:
            held.close()
        else:
            os.chmod(target.parent, 0o755)
    after = snapshot(folder)
    ok("D2 a really locked program file (" + ("held open" if WIN else "read-only folder")
       + f"): the update stops ({time.time() - t0:.1f} s) and the old release is back, complete",
       "could not be replaced" in err and all(after.get(k) == v for k, v in before.items())
       and is_release(folder, OLD_REL, False) == [] and no_leftovers(folder)
       and own_untouched(folder) == [], err[:160])

    # D3: stopped where no code can tidy up (the computer goes off) after 5 moves
    folder = make_old(OUT / "d3" / "PeterPiper")
    zp = make_new_zip(OUT / "d3" / "new.zip")
    p = U.plan(zp, folder)
    moved = []

    def cut(rel):
        if len(moved) == 5:
            raise PowerCut()
        moved.append(rel)

    try:
        U.apply_in_place(zp, folder, p, _hook=cut)
        stopped = False
    except PowerCut:
        stopped = True
    j = json.loads(UF.journal_path(folder).read_text(encoding="utf-8"))
    st = folder / "_update_backup" / j["staging"]
    bk = folder / "_update_backup" / j["backup"]
    new_now = [k for k in CHANGED + ADDED if (folder / k).is_file()
               and (folder / k).read_bytes() == NEW_REL[k]]
    ok("D3 stopped dead after 5 moves: 5 program files are new, the rest and BOTH launchers "
       "are still the old ones; the to-do list, the staged new files and the backup of every "
       "old file are on the disk",
       stopped and sorted(new_now) == sorted(moved) and len(moved) == 5
       and (folder / "PeterPiper.bat").read_bytes() == OLD_REL["PeterPiper.bat"]
       and (folder / "PeterPiper.command").read_bytes() == OLD_REL["PeterPiper.command"]
       and all((st / k).is_file() for k in CHANGED + ADDED if k not in moved)
       and all((bk / k).read_bytes() == OLD_REL[k] for k in CHANGED + DROPPED),
       f"moved {moved}")
    try:
        U.apply_in_place(zp, folder, U.plan(zp, folder))
        refused = ""
    except RuntimeError as exc:
        refused = str(exc)
    ok("D3 ... another update is refused until that one is finished",
       "has not finished" in refused, refused)
    ok("D3 ... a start within the same minute leaves it alone (a second PeterPiper window may "
       "be the one that is updating)", UF.finish_at_start(folder) == ""
       and UF.journal_path(folder).exists())
    old_time = time.time() - 600
    os.utime(UF.journal_path(folder), (old_time, old_time))
    did = UF.finish_at_start(folder)
    ok("D3 ... the next start finishes the update before the program is loaded: the folder is "
       "the new release, complete, launchers included; nothing is left behind",
       did == "finished" and is_release(folder, NEW_REL) == []
       and not any((folder / d).exists() for d in DROPPED) and no_leftovers(folder)
       and own_untouched(folder) == [], did)
    ok("D3 ... and a start after that has nothing to do", UF.finish_at_start(folder) == "")
    src = (REPO / "app" / "PeterPiper.py").read_text(encoding="utf-8")
    at = src.index("finish_at_start(")
    ok("D3 app/PeterPiper.py calls finish_at_start before it loads the program (static: its "
       "text) - nothing of the package is imported before it - and can never be stopped by it",
       at < src.index("from peterpiper.app import main")
       and at < src.index("from peterpiper.selftest")
       and not re.search(r"^\s*(from|import)\s+peterpiper", src[:at], re.M)
       and "except Exception" in src[at:src.index('if "--selftest" in sys.argv')])

    # the same with the real app/PeterPiper.py, run for real in a made-up folder: the
    # update that was cut off replaces peterpiper/__init__.py, and the program that then
    # starts (a stand-in for peterpiper/app.py) must already be the NEW one
    f = OUT / "d3b" / "PeterPiper"
    shutil.rmtree(f.parent, ignore_errors=True)
    mk(f / "app" / "PeterPiper.py", (REPO / "app" / "PeterPiper.py").read_bytes())
    mk(f / "app" / "peterpiper" / "updatefinish.py",
       (REPO / "app" / "peterpiper" / "updatefinish.py").read_bytes())
    init = "app/peterpiper/__init__.py"
    mk(f / init, b"__version__ = 'old'\n")
    mk(f / "app" / "peterpiper" / "app.py",
       b"def main():\n"
       b"    import pathlib, peterpiper\n"
       b"    pathlib.Path(__file__).resolve().parents[2].joinpath('started.txt')"
       b".write_text(peterpiper.__version__)\n"
       b"    return 0\n")
    new_init = b"__version__ = 'new'\n"
    mk(f / "_update_backup" / "t.new" / init, new_init)
    mk(f / "_update_backup" / "t" / init, b"__version__ = 'old'\n")
    jp = UF.journal_path(f)
    jp.write_text(json.dumps({"backup": "t", "staging": "t.new", "put": [init], "new": [],
                              "remove": [], "last": [],
                              "sha": {init: hashlib.sha256(new_init).hexdigest()}}),
                  encoding="utf-8")
    os.utime(jp, (old_time, old_time))
    r = subprocess.run([sys.executable, "-B", str(f / "app" / "PeterPiper.py")],
                       capture_output=True, text=True, timeout=300,
                       env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    started = (f / "started.txt").read_text() if (f / "started.txt").is_file() else "-"
    ok("D3 ... run for real: app/PeterPiper.py finishes a cut-off update first, and the "
       "program it then starts is the new one (a stand-in for the window)",
       r.returncode == 0 and started == "new" and not jp.exists()
       and (f / init).read_bytes() == new_init,
       f"rc={r.returncode} started={started} {r.stderr[-200:]}")
    text = (REPO / "app" / "peterpiper" / "updatefinish.py").read_text(encoding="utf-8")
    ok("D3 updatefinish.py uses Python's own library only (it runs before the program)",
       not re.search(r"^\s*(from|import)\s+(PySide6|numpy|peterpiper|\.)", text, re.M))

    # D4: stopped dead, and the next start cannot finish (a staged file is lost)
    folder = make_old(OUT / "d4" / "PeterPiper")
    zp = make_new_zip(OUT / "d4" / "new.zip")
    before = snapshot(folder)
    p = U.plan(zp, folder)
    moved = []
    try:
        U.apply_in_place(zp, folder, p, _hook=cut)
    except PowerCut:
        pass
    j = json.loads(UF.journal_path(folder).read_text(encoding="utf-8"))
    st = folder / "_update_backup" / j["staging"]
    lost = next(k for k in j["put"] if (st / k).is_file())
    (st / lost).unlink()
    os.utime(UF.journal_path(folder), (old_time, old_time))
    did = UF.finish_at_start(folder)
    after = snapshot(folder)
    ok("D4 stopped dead and a staged file is lost: the next start puts the OLD release back, "
       "complete (never a mix), and tidies up",
       did == "put back" and all(after.get(k) == v for k, v in before.items())
       and is_release(folder, OLD_REL, False) == [] and no_leftovers(folder)
       and not any((folder / a).exists() for a in ADDED) and own_untouched(folder) == [],
       f"{did}; lost {lost}; differs {[k for k, v in before.items() if after.get(k) != v]}")

    # D5: a problem while the update is prepared - nothing of the program was touched
    folder = make_old(OUT / "d5" / "PeterPiper")
    zp = make_new_zip(OUT / "d5" / "new.zip")
    before = snapshot(folder)
    p = U.plan(zp, folder)
    real, calls = U._set_mode, []

    def bad_mode(*a, **k):
        calls.append(1)
        if len(calls) == 3:
            raise OSError(28, "made-up: no space left on the disk")
        return real(*a, **k)

    U._set_mode = bad_mode
    try:
        U.apply_in_place(zp, folder, p)
        err = ""
    except OSError as exc:
        err = str(exc)
    finally:
        U._set_mode = real
    ok("D5 a problem while the new files are prepared (made-up 'disk full'): the folder is "
       "untouched - not one file differs, nothing is added",
       "no space left" in err and snapshot(folder) == before, err)
    data = bytearray(zp.read_bytes())
    data[200:260] = b"\x00" * 60
    mk(OUT / "d5" / "damaged.zip", bytes(data))
    try:
        U.plan(OUT / "d5" / "damaged.zip", folder)
        refused = False
    except Exception:                                              # noqa: BLE001
        refused = True
    ok("D5 a damaged download is refused before anything is planned",
       refused and snapshot(folder) == before)


# ===================================================================== E
def part_e():
    dev = make_old(OUT / "e" / "PeterPiper")
    (dev / ".git").mkdir()
    ok("E a folder with .git is a developer copy, whatever launchers it has",
       U.kind_of_install(dev) == "developer" and U.kind_of_install() == "developer")
    # a to-do list in a developer copy (it cannot get there through the window) is ignored
    mk(dev / "_update_backup" / "x.new" / "app" / "peterpiper" / "a.py", b"A new\n")
    mk(UF.journal_path(dev), json.dumps({"backup": "x", "staging": "x.new", "new": [],
                                         "put": ["app/peterpiper/a.py"], "remove":
                                         ["app/peterpiper/gone.py"], "last": []}))
    old_time = time.time() - 600
    os.utime(UF.journal_path(dev), (old_time, old_time))
    before = snapshot(dev)
    ok("E the start of a developer copy never finishes (or starts) an update: nothing changes",
       UF.finish_at_start(dev) == "" and snapshot(dev) == before)
    src = (REPO / "app" / "peterpiper" / "gui" / "updatedlg.py").read_text(encoding="utf-8")
    i = src.index('if kind == "developer":')
    ok("E the update window offers a developer copy no update button (static: its text)",
       "update it with git" in src[i:i + 300] and "b_up = None" in src[i:i + 300]
       and "if b_up is None or hit is not b_up" in src)
    from peterpiper import updatecheck as UC
    ok("E ... and a developer copy never asks for a new version by itself",
       not UC.allowed("developer"))


# ===================================================================== F
HELPER_43 = r'''
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import peterpiper
from peterpiper import updater as U
zp, inst = Path(sys.argv[2]), Path(sys.argv[3])
out = {"version": peterpiper.__version__, "app_name": peterpiper.APP_NAME,
       "file": str(Path(U.__file__).resolve()),
       "takes": (U.pick_asset({"assets": [{"name": zp.name}]}) or {}).get("name"),
       "launcher": U.launcher_name()}
before = {str(p): p.read_bytes() for p in inst.rglob("*") if p.is_file()}
p = U.plan(zp, inst)
out["plan"] = {"mode": p["mode"], "top": p["top"], "why": p["why"]}
try:
    dest = U.unpack_new_folder(zp, inst)
    out["dest"] = str(dest)
    out["error"] = ""
except Exception as exc:
    out["dest"], out["error"] = "", repr(exc)
out["old_unchanged"] = before == {str(p): p.read_bytes() for p in inst.rglob("*") if p.is_file()}
try:
    U.unpack_new_folder(zp, inst)
    out["second"] = ""
except RuntimeError as exc:
    out["second"] = str(exc)
print("RESULT " + json.dumps(out))
'''


def part_f():
    if not (OLD43 / "peterpiper" / "updater.py").is_file():
        print(f"SKIP F (the PeterPiper 4.3 program is not at {OLD43.parent} on this computer)")
        return
    zp = BUILT.get("zip")
    real_zip = zp is not None
    if not real_zip:
        zp = make_new_zip(OUT / "f" / f"PeterPiperV{XY}.zip")
    base = OUT / "f" / "Programs"
    inst = base / "PeterPiperV4.3"
    for n in ("PeterPiperV4.3.bat", "PeterPiperV4.3.command", "READ ME.txt",
              "app/peterpiper/__init__.py", "app/PeterPiper.py"):
        mk(inst / n)
    shutil.copy2(REPO / "app" / "requirements.txt", inst / "app" / "requirements.txt")
    helper = mk(OUT / "f" / "ask_43.py", HELPER_43)

    def look43():
        return sorted((str(q), q.stat().st_size, q.stat().st_mtime_ns)
                      for q in OLD43.rglob("*") if q.is_file())
    before43 = look43()
    env = dict(os.environ, PETERPIPER_HOME=str(OUT / "f" / "home43"), PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, "-B", str(helper), str(OLD43), str(zp), str(inst)],
                       capture_output=True, text=True, env=env, timeout=600)
    line = next((ln for ln in r.stdout.splitlines() if ln.startswith("RESULT ")), "")
    if not line:
        ok("F the 4.3 updater ran in its own Python", False, (r.stdout + r.stderr)[-400:])
        return
    o = json.loads(line[7:])
    ok("F this is the real 4.3 updater (its own files, version 4.3.x), read only",
       o["version"].startswith("4.3.") and o["app_name"] == "PeterPiperV4.3"
       and Path(o["file"]).parent == (OLD43 / "peterpiper").resolve(), str(o["file"]))
    ok(f"F 4.3 takes the release file {zp.name} (its name still fits PeterPiperV<x.y>.zip)",
       o["takes"] == zp.name, str(o["takes"]))
    ok("F 4.3 plans a NEW folder for it ('its program folder is new'), never its own folder",
       o["plan"] == {"mode": "new_folder", "top": "PeterPiper", "why": "its program folder is new"},
       str(o["plan"]))
    dest = Path(o["dest"]) if o["dest"] else None
    good = (dest is not None and dest == base / "PeterPiper" and not o["error"]
            and (dest / "PeterPiper.bat").is_file() and (dest / "PeterPiper.command").is_file()
            and (dest / "app" / "PeterPiper.py").is_file() and o["old_unchanged"])
    if good and not WIN:
        good = os.access(dest / "PeterPiper.command", os.X_OK)
    ok("F 4.3 unpacks it without an error into the folder 'PeterPiper' next to PeterPiperV4.3 "
       "(both launchers there" + ("" if WIN else ", the .command executable")
       + "); the 4.3 folder is unchanged", good, str(o["error"] or o["dest"]))
    ok("F a second try does not overwrite it: 4.3 says a folder named PeterPiper is already "
       "there and to start PeterPiper from it",
       "A folder named PeterPiper is already next to this one" in o["second"]
       and "Start PeterPiper from there" in o["second"], o["second"])
    dlg = (OLD43 / "peterpiper" / "gui" / "updatedlg.py").read_text(encoding="utf-8")
    named = o["launcher"]
    stand_in = dest is not None and (dest / named).is_file() and (not real_zip or (
        U.STAND_IN_MARK in (dest / named).read_text(encoding="utf-8", errors="replace")))
    ok("F 4.3 cannot be changed: its message says 'Start it with " + named + " in that "
       "folder' and it opens the folder - the real zip has a file of that name there (a "
       "stand-in that starts PeterPiper, part I)",
       "Start it with {U.launcher_name()} in that folder" in dlg
       and "W.open_path(str(dest))" in dlg and named.startswith("PeterPiperV4.3.")
       and named in U.STAND_INS and (stand_in if real_zip else True), named)
    if real_zip and dest is not None:
        with zipfile.ZipFile(zp) as zz:
            want = sorted(n[len("PeterPiper/"):] for n in zz.namelist() if not n.endswith("/"))
        got = sorted(q.relative_to(dest).as_posix() for q in dest.rglob("*") if q.is_file())
        ok("F (the zip built from this repository) every file of the release is in the new "
           "folder, the list of files too", got == want and (dest / U.MANIFEST).is_file(),
           f"{len(got)} of {len(want)}")
    ok("F nothing in the real 4.3 program folder was written by this (same files, sizes and "
       "times as before; it ran with python -B)", look43() == before43, f"{len(before43)} files")


def part_f2():
    # 4.4, started from the folder "PeterPiper", finds a 4.3 folder next to it (and 4.3's
    # install) - made-up folders, so this also runs where the real 4.3 is not there
    base = OUT / "f2" / "Programs"
    inst, dest = base / "PeterPiperV4.3", base / "PeterPiper"
    for n in ("PeterPiperV4.3.bat", "PeterPiperV4.3.command", "READ ME.txt",
              "app/peterpiper/__init__.py", "app/PeterPiper.py"):
        mk(inst / n)
    for n in ("PeterPiper.bat", "PeterPiper.command", "READ ME.txt",
              "app/peterpiper/__init__.py", "app/PeterPiper.py", U.MANIFEST):
        mk(dest / n)
    profile = OUT / "f2" / "you"
    mk(profile / ".PeterPiperV4.3" / "venv" / "installed_requirements.txt")
    mk(profile / ".PeterPiperV4.3" / "shortcuts_for.txt",
       str(inst / ("PeterPiperV4.3.command" if not WIN else "PeterPiperV4.3.bat")) + "\n")
    mk(profile / ".PeterPiper" / "venv" / "installed_requirements.txt")   # 4.4's own install
    mk(profile / ".PeterPiper" / "shortcuts_for.txt", str(dest / "PeterPiper.bat") + "\n")
    copy2 = base / "PeterPiper copy"                        # a second 4.4 folder: not "older"
    mk(copy2 / "PeterPiper.bat")
    mk(copy2 / "app" / "peterpiper" / "__init__.py")
    pl = A.Places(profile=profile, program=dest, data=OUT / "f2" / "data", running=(4, 4),
                  running_bat=dest / "PeterPiper.bat")
    found = A.find(pl)
    ok("F2 absorb (4.4 running in 'PeterPiper'): finds PeterPiper 4.3 - the folder "
       "PeterPiperV4.3 next to it and ~/.PeterPiperV4.3 - and nothing else",
       len(found) == 1 and found[0].version == (4, 3) and found[0].programs == [inst]
       and found[0].home == profile / ".PeterPiperV4.3" and found[0].absorbable, str(found))
    ok("F2 ... a folder or install without a version in its name (this one, ~/.PeterPiper, a "
       "second copy) is never seen as an older version",
       A._program_version(dest) is None and A._program_version(copy2) is None
       and not A.HOME_RE.match(".PeterPiper") and A.HOME_RE.match(".PeterPiperV4.3") is not None)
    dp = A.default_places()
    ok("F2 ... what the shortcuts should start is PeterPiper.bat / PeterPiper.command",
       dp.running_bat is not None and dp.running_bat.name == U.launcher_name(), str(dp.running_bat))


# ===================================================================== G
def find_bash():
    if not WIN:
        return shutil.which("bash")
    for c in (r"C:\Program Files\Git\bin\bash.exe", r"C:\Program Files\Git\usr\bin\bash.exe"):
        if os.path.exists(c):
            return c
    w = shutil.which("bash")
    return w if w and "system32" not in w.lower() else None


def sh(p) -> str:
    """A path as bash wants it (Git Bash on Windows: /c/..., so it can go into PATH)."""
    s = str(p).replace("\\", "/")
    if WIN and re.match(r"^[A-Za-z]:/", s):
        s = "/" + s[0].lower() + s[2:]
    return s


STAND_IN = r'''#!/bin/bash
# A stand-in for Python in the launcher tests (dev_tests/test_v44_onefolder.py):
# it installs nothing and downloads nothing; it notes what it was asked to do.
[ -n "$PP_FAKE_LOG" ] && printf '%s\n' "$*" >> "$PP_FAKE_LOG"
case "$1" in
    --version) echo "Python 3.12.4"; exit 0 ;;
    -c) case "$2" in *platform*) echo "# Python 3.12.4, a stand-in" ;; esac; exit 0 ;;
    -m)
        case "$2" in
            venv) for d; do :; done
                  mkdir -p "$d/bin" && cp "$0" "$d/bin/python" && chmod +x "$d/bin/python"
                  exit $? ;;
            pip) [ "$3" = "freeze" ] && echo "numpy==9.9.9"; exit 0 ;;
        esac
        exit 0 ;;
    *install_progress.py)
        if [ "$2" = "install" ]; then
            case "$3" in
                */requirements.txt) [ -n "$PP_FAKE_FAIL_EXACT" ] && { echo "stand-in: no"; exit 1; } ;;
            esac
            echo "stand-in: nothing is installed ($3)"
            exit 0
        fi
        echo "   all packages OK"
        exit 0 ;;
esac
exit 0
'''


def mini(dest: Path, launcher: Path) -> Path:
    """The launcher plus the few files it looks at."""
    (dest / "app" / "peterpiper").mkdir(parents=True, exist_ok=True)
    shutil.copy2(launcher, dest / launcher.name)
    for f in ("requirements.txt", "requirements-compatible.txt", "install_progress.py"):
        shutil.copy2(REPO / "app" / f, dest / "app" / f)
    mk(dest / "app" / "PeterPiper.py", b"raise SystemExit('the tests never open the program')\n")
    shutil.copy2(REPO / "app" / "peterpiper" / "__init__.py",
                 dest / "app" / "peterpiper" / "__init__.py")
    shutil.copytree(REPO / "app" / "peterpiper" / "assets", dest / "app" / "peterpiper" / "assets",
                    dirs_exist_ok=True)
    return dest / launcher.name


def code_of(text: str, comment: str) -> str:
    return "\n".join(ln for ln in text.splitlines()
                     if not ln.strip().lower().startswith(comment))


def part_g_static():
    bat = BAT.read_bytes().decode("ascii")
    cmd = CMD.read_bytes().decode("ascii")
    bcode, ccode = code_of(bat, "rem"), code_of(cmd, "#")
    ok("G (static) both launchers: the packages home is .PeterPiper, the same for every "
       "version; PETERPIPER_HOME still moves it",
       'set "HOME_DIR=%USERPROFILE%\\.PeterPiper"' in bat
       and 'if defined PETERPIPER_HOME set "HOME_DIR=%PETERPIPER_HOME%"' in bat
       and 'PP_NAME="PeterPiper"' in cmd and 'HOME_DIR="$HOME/.$PP_NAME"' in cmd
       and '[ -n "$PETERPIPER_HOME" ] && HOME_DIR="$PETERPIPER_HOME"' in cmd)
    ok("G (static) both launchers: an install of 4.3 or older is never used, copied or moved "
       "(no older home is named in the code, nothing copies or moves a venv)",
       ".PeterPiperV" not in bcode and ".PD4navV" not in bcode and ".PeterPiperV" not in ccode
       and not [ln for ln in bcode.splitlines() if "venv" in ln.lower()
                and re.search(r"\b(copy|xcopy|robocopy|move|ren|rename)\b", ln, re.I)]
       and not [ln for ln in ccode.splitlines() if "venv" in ln
                and re.search(r"\b(cp|mv|ditto|rsync)\b", ln)])
    ok("G (static) both launchers: no version in their own text - what the window shows is "
       "read from app/peterpiper/__init__.py",
       not re.search(r"PeterPiper(V| )\d\.\d", bcode) and not re.search(r"PeterPiper(V| )\d\.\d",
                                                                         ccode)
       and '"%%A"=="__version__"' in bat and "s/^__version__ = " in cmd)
    ok("G (static) both launchers: the stamps are copies of the two package lists, compared "
       "byte for byte at every start; another list -> the 'updated' text, then the usual "
       "install into the SAME install",
       'fc /b "%STAMP%" "%APP%\\requirements.txt" >nul 2>&1 || goto pkgchanged' in bat
       and 'fc /b "%STAMPC%" "%APP%\\requirements-compatible.txt" >nul 2>&1 || goto pkgchanged'
       in bat and ':pkgchanged\r\nset "UPDATED=1"\r\n' in bat
       and 'cmp -s "$STAMP" "$APP/requirements.txt"' in cmd
       and '[ ! -f "$STAMPC" ] || cmp -s "$STAMPC" "$APP/requirements-compatible.txt"' in cmd
       and "UPDATED=1" in cmd)
    said = "PeterPiper was updated - getting the packages it needs"
    ok("G (static) both launchers say, word for word: 'PeterPiper was updated - getting the "
       "packages it needs (a few minutes, once)'",
       all(said in t and "(a few minutes, once)" in t for t in (bat, cmd)))
    ok("G (static) both launchers: the first-time text says it happens once and that later "
       "versions keep this install",
       all("This happens only once" in t and "updates itself in this folder and keeps" in t
           and "a new version does not install again" in t for t in (bat, cmd)))
    ok("G (static) both launchers write the stamps only after the packages were checked: "
       "requirements.txt always, the compatible list only when it was installed",
       bat.index("call :checkpkgs") < bat.index('copy /y "%APP%\\requirements.txt" "%STAMP%"')
       < bat.index('if defined COMPAT copy /y "%APP%\\requirements-compatible.txt" "%STAMPC%"')
       and 'if not defined COMPAT if exist "%STAMPC%" del "%STAMPC%"' in bat
       and cmd.index("if ! pp_checkpkgs; then") < cmd.index('cp "$APP/requirements.txt" "$STAMP"')
       < cmd.index('cp "$APP/requirements-compatible.txt" "$STAMPC"')
       and 'rm -f "$STAMPC"' in cmd)
    ok("G (static) both launchers note the SHA-256 of the installed list in "
       "installed_versions.txt",
       "# SHA-256 of that list: " in bat and "hashlib.sha256" in bat
       and '# SHA-256 of that list: $(pp_sha256 "$APP/$listfile")' in cmd)
    run = [ln for ln in bat.split("\r\n") if 'pythonw.exe" -X faulthandler' in ln]
    ok("G (static) the .bat starts the program on ONE line with everything that follows it "
       "(an update replaces the .bat while it runs); a crash goes to the label :crashed",
       len(run) == 1 and run[0].endswith('2> "%LOG%" && (del "%LOG%" >nul 2>&1 & exit /b 0) '
                                         '|| goto crashed') and "\r\n:crashed\r\n" in bat)
    tail = cmd[cmd.index('if [ "$PETERPIPER_SOURCE_ONLY" != "1" ]; then'):]
    ok("G (static) the .command runs from functions and one last 'if' block, so bash has read "
       "all of it before the program starts (an update replaces the file by renaming)",
       tail.strip().splitlines() == ['if [ "$PETERPIPER_SOURCE_ONLY" != "1" ]; then',
                                     '    pp_main "$@"', "    exit $?", "fi"])
    bad = [p for p in (r"declare -A", r"\bmapfile\b", r"\breadarray\b", r"\$\{[A-Za-z_]+,,",
                       r"\$\{[A-Za-z_]+\^\^", r"\|&", r"&>>", r"\bcoproc\b", r"\bglobstar\b")
           if re.search(p, ccode)]
    ok("G (static) the .command still uses nothing newer than macOS' bash 3.2", not bad, str(bad))


def run_bat(bat: Path, env_extra: dict, log: str, only=True):
    sys32 = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PETERPIPER_", "UV_"))}
    env.update({"PATH": sys32, "PETERPIPER_NO_SHORTCUTS": "1"})
    if only:
        env["PETERPIPER_INSTALL_ONLY"] = "1"
    env.update(env_extra)
    p = subprocess.run(["cmd.exe", "/d", "/c", "call", str(bat)], env=env,
                       stdin=subprocess.DEVNULL, capture_output=True, timeout=300)
    out = (p.stdout + p.stderr).decode("mbcs", "replace")
    (OUT / log).write_text(out, encoding="utf-8")
    return p.returncode, out


def part_g_bat():
    if not WIN:
        print("SKIP G the .bat runs (Windows only)")
        return
    base = OUT / "g bat & (x)"
    bat = mini(base / "PeterPiper", BAT)
    req = (REPO / "app" / "requirements.txt").read_bytes()
    comp = (REPO / "app" / "requirements-compatible.txt").read_bytes()
    home = base / "home (1)"
    venv = home / "venv"
    # a real, empty private Python that starts (no pip, no packages; nothing is downloaded)
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(venv)], check=True)
    stamp, stampc = venv / "installed_requirements.txt", venv / "installed_requirements-compatible.txt"
    env = {"PETERPIPER_HOME": str(home)}
    stamp.write_bytes(req)
    rc, out = run_bat(bat, env, "bat_same.log")
    ok("G .bat (real cmd.exe): the stamp equals the package list -> 'Already installed', "
       "nothing else", rc == 0 and "Already installed and up to date" in out
       and "was updated" not in out and "first-time setup" not in out, f"rc={rc}")
    stamp.write_bytes(req + b"# another list\r\n")
    rc, out = run_bat(bat, env, "bat_updated.log")
    said = "PeterPiper was updated - getting the packages it needs"
    ok("G .bat: the stamp differs (an update brought another list) -> '" + said + " (a few "
       "minutes, once)', not the first-time text",
       said in out and "(a few minutes, once)" in out and "first-time setup" not in out
       and f"PeterPiper {XY} - packages for the new version" in out, f"rc={rc}")
    ok("G .bat: ... it then goes on to the usual install (here it stops at 'Python is not "
       "installed': the test gives it no Python, so nothing can be downloaded) and the stamp "
       "stays as it was until an install has really finished",
       rc == 1 and "Python is not installed" in out
       and stamp.read_bytes() == req + b"# another list\r\n" and not stampc.exists(), f"rc={rc}")
    stamp.write_bytes(req)
    stampc.write_bytes(comp)
    rc, out = run_bat(bat, env, "bat_compat_same.log")
    ok("G .bat: compatible versions were installed and both lists are unchanged -> 'Already "
       "installed'", rc == 0 and "Already installed and up to date" in out, f"rc={rc}")
    stampc.write_bytes(comp + b"# another list\r\n")
    rc, out = run_bat(bat, env, "bat_compat_updated.log")
    ok("G .bat: ... and when only the compatible list changed -> the 'updated' text too",
       said in out and "first-time setup" not in out, f"rc={rc}")
    stampc.unlink()
    rc, out = run_bat(bat, {"PETERPIPER_HOME": str(base / "home (2)")}, "bat_first.log")
    ok("G .bat: no install yet -> the first-time text (happens once; later versions keep this "
       "install), never the 'updated' text",
       f"PeterPiper {XY} - first-time setup" in out and "This happens only once" in out
       and "a new version does not install again" in out and said not in out, f"rc={rc}")
    # an identical install of 4.3 in the (fake) user folder is not used
    prof = base / "profile"
    shutil.copytree(venv, prof / ".PeterPiperV4.3" / "venv")
    rc, out = run_bat(bat, {"USERPROFILE": str(prof)}, "bat_no_reuse.log")
    ok("G .bat: an identical install of PeterPiper 4.3 (~\\.PeterPiperV4.3) is not used: the "
       "first start sets up ~\\.PeterPiper and writes nothing into 4.3's folder",
       "first-time setup" in out and "Already installed" not in out
       and (prof / ".PeterPiper").is_dir() and ".PeterPiperV4.3" not in out
       and sorted(q.name for q in (prof / ".PeterPiperV4.3").iterdir()) == ["venv"], f"rc={rc}")

    # the program replaces PeterPiper.bat while the .bat is running (an update in place)
    old = BAT.read_bytes()
    pad = b"rem a line of the new release\r\n" * 211
    new_same = old.replace(b"@echo off\r\n", b"@echo off\r\n" + pad, 1)
    new_crash = (b"@echo off\r\n" + pad + b"echo WRONG-PLACE\r\nexit /b 9\r\n:crashed\r\n"
                 b"echo NEW-CRASHED %errorlevel%\r\nexit /b 7\r\n" + pad)
    stamp.write_bytes(req)

    def start(code: int, new_bat: bytes, log: str):
        shutil.copy2(BAT, bat)
        mk(bat.parent / "new launcher.bin", new_bat)
        mk(bat.parent / "app" / "PeterPiper.py", (
            "import os, shutil, sys\n"
            "here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))\n"
            "tmp = os.path.join(here, 'PeterPiper.bat.update-tmp')\n"
            "shutil.copyfile(os.path.join(here, 'new launcher.bin'), tmp)\n"
            "os.replace(tmp, os.path.join(here, 'PeterPiper.bat'))\n"
            "sys.stderr.write('the stand-in program wrote this\\n')\n"
            f"sys.exit({code})\n").encode("ascii"))
        for q in home.glob("error_*.txt"):
            q.unlink()
        rc, out = run_bat(bat, env, log, only=False)
        return rc, out, list(home.glob("error_*.txt"))

    rc, out, logs = start(0, new_same, "bat_replaced_ok.log")
    ok("G .bat: a stand-in program (never the real one) replaces PeterPiper.bat while the .bat "
       "runs and ends normally -> the .bat ends cleanly (exit 0, no stray command, log removed)",
       rc == 0 and "is not recognized" not in out and "WRONG-PLACE" not in out and not logs
       and f"PeterPiper {XY} runs in its own window" in out
       and bat.read_bytes() == new_same, f"rc={rc} logs={len(logs)}")
    rc, out, logs = start(0, new_crash, "bat_replaced_other.log")
    ok("G .bat: ... also when the new .bat is a completely different file",
       rc == 0 and "WRONG-PLACE" not in out and "NEW-CRASHED" not in out and not logs,
       f"rc={rc}")
    rc, out, logs = start(5, new_crash, "bat_replaced_crash.log")
    ok("G .bat: ... and when the program ends with an error, the NEW .bat's :crashed part "
       "runs, with the exit code and the log kept",
       rc == 7 and "NEW-CRASHED 5" in out and "WRONG-PLACE" not in out and len(logs) == 1
       and "stand-in program wrote this" in logs[0].read_text(errors="replace"), f"rc={rc}")
    rc, out, logs = start(-1073741819, new_crash, "bat_replaced_crash_neg.log")
    ok("G .bat: ... a negative exit code (a crash inside Windows / Qt) is not missed",
       rc == 7 and "NEW-CRASHED -1073741819" in out, f"rc={rc}")


def run_cmd(bash, launcher: Path, env_extra: dict, log: str, path_dirs=()):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PETERPIPER_", "UV_", "PP_"))}
    env.update({"PETERPIPER_ANY_SYSTEM": "1", "PETERPIPER_INSTALL_ONLY": "1",
                "PETERPIPER_NO_SHORTCUTS": "1", "PETERPIPER_PATH_ONLY": "1"})
    env.update(env_extra)
    path = ":".join([sh(d) for d in path_dirs] + ["/usr/bin", "/bin"])
    home = env.pop("FAKE_HOME", "")
    script = f'PATH="{path}"; export PATH; '
    if home:
        script += f'HOME="{home}"; export HOME; '
    script += f'bash "{sh(launcher)}"'
    p = subprocess.run([bash, "-c", script], env=env, stdin=subprocess.DEVNULL,
                       capture_output=True, timeout=300)
    out = (p.stdout + p.stderr).decode("utf-8", "replace")
    (OUT / log).write_text(out, encoding="utf-8")
    return p.returncode, out


def part_g_command():
    bash = find_bash()
    if not bash:
        print("SKIP G the .command runs (no bash on this computer)")
        return
    r = subprocess.run([bash, "-n", sh(CMD)], capture_output=True, text=True)
    ok("G .command: bash -n finds no syntax error", r.returncode == 0, r.stderr[:300])
    base = OUT / "g cmd & (x)"
    cmd = mini(base / "PeterPiper", CMD)
    app = cmd.parent / "app"
    req = (app / "requirements.txt").read_bytes()
    comp = (app / "requirements-compatible.txt").read_bytes()
    fakebin = base / "fakebin"
    mk(fakebin / "python3.12", STAND_IN.encode("ascii"))
    os.chmod(fakebin / "python3.12", 0o755)
    home = base / "home 1"
    venv = home / "venv"
    mk(venv / "bin" / "python", STAND_IN.encode("ascii"))
    os.chmod(venv / "bin" / "python", 0o755)
    stamp, stampc = venv / "installed_requirements.txt", venv / "installed_requirements-compatible.txt"
    calls = base / "calls.txt"
    env = {"PETERPIPER_HOME": sh(home), "PP_FAKE_LOG": sh(calls)}
    said = "PeterPiper was updated - getting the packages it needs"

    def asked() -> str:
        t = calls.read_text(encoding="utf-8", errors="replace") if calls.exists() else ""
        calls.unlink(missing_ok=True)
        return t

    stamp.write_bytes(req)
    rc, out = run_cmd(bash, cmd, env, "cmd_same.log", [fakebin])
    a = asked()
    ok("G .command (real bash, a stand-in python that installs nothing): the stamp equals the "
       "package list -> 'Already installed', no install step is run",
       rc == 0 and "Already installed and up to date" in out and said not in out
       and "install_progress.py install" not in a and "venv" not in a, f"rc={rc}")
    stamp.write_bytes(req + b"# another list\n")
    rc, out = run_cmd(bash, cmd, env, "cmd_updated.log", [fakebin])
    a = asked()
    ok("G .command: the stamp differs -> '" + said + " (a few minutes, once)', not the "
       "first-time text", said in out and "(a few minutes, once)" in out
       and "first-time setup" not in out
       and f"PeterPiper {XY} - packages for the new version" in out, f"rc={rc}")
    ok("G .command: ... the packages go into the SAME install: no new private Python is made, "
       "the install step gets app/requirements.txt, then the packages are checked",
       rc == 0 and "-m venv" not in a and "Setting up a private Python" not in out
       and re.search(r"install_progress\.py install .*/app/requirements\.txt --require", a)
       is not None
       and "install_progress.py check numpy" in a and "Setup finished." in out, a[-300:])
    iv = (venv / "installed_versions.txt").read_text(encoding="utf-8", errors="replace") \
        if (venv / "installed_versions.txt").exists() else ""
    ok("G .command: ... afterwards the stamp is the new list (no compatible stamp), and "
       "installed_versions.txt names the version, the list and its SHA-256",
       stamp.read_bytes() == req and not stampc.exists()
       and f"# PeterPiper {XY} install, " in iv and "# package list: requirements.txt" in iv
       and f"# SHA-256 of that list: {hashlib.sha256(req).hexdigest()}" in iv, iv[:200])
    rc, out = run_cmd(bash, cmd, env, "cmd_again.log", [fakebin])
    asked()
    ok("G .command: ... and the start after that is up to date again",
       rc == 0 and "Already installed and up to date" in out and said not in out, f"rc={rc}")
    # the exact versions cannot be installed -> the compatible list, and its stamp
    stamp.write_bytes(req + b"# another list\n")
    rc, out = run_cmd(bash, cmd, dict(env, PP_FAKE_FAIL_EXACT="1"), "cmd_compat.log", [fakebin])
    a = asked()
    iv = (venv / "installed_versions.txt").read_text(encoding="utf-8", errors="replace")
    ok("G .command: when the exact versions cannot be installed, the compatible list is, and "
       "then BOTH stamps are written (and the SHA-256 noted is the compatible list's)",
       rc == 0 and "Trying the compatible versions instead" in out
       and re.search(r"install .*/app/requirements-compatible\.txt --require", a) is not None
       and stamp.read_bytes() == req and stampc.exists() and stampc.read_bytes() == comp
       and "# package list: requirements-compatible.txt" in iv
       and f"# SHA-256 of that list: {hashlib.sha256(comp).hexdigest()}" in iv, f"rc={rc}")
    rc, out = run_cmd(bash, cmd, env, "cmd_compat_same.log", [fakebin])
    asked()
    ok("G .command: ... both lists unchanged -> 'Already installed'",
       rc == 0 and "Already installed and up to date" in out, f"rc={rc}")
    stampc.write_bytes(comp + b"# another list\n")
    rc, out = run_cmd(bash, cmd, env, "cmd_compat_updated.log", [fakebin])
    asked()
    ok("G .command: ... only the compatible list changed -> the 'updated' text; this time the "
       "exact versions install, so the compatible stamp is removed",
       rc == 0 and said in out and "first-time setup" not in out and not stampc.exists()
       and stamp.read_bytes() == req, f"rc={rc}")
    # a first start: no install yet; an identical install of 4.3 in the (fake) home is not used
    fhome = base / "you"
    old = fhome / ".PeterPiperV4.3" / "venv"
    mk(old / "bin" / "python", STAND_IN.encode("ascii"))
    os.chmod(old / "bin" / "python", 0o755)
    mk(old / "installed_requirements.txt", req)
    rc, out = run_cmd(bash, cmd, {"FAKE_HOME": sh(fhome), "PP_FAKE_LOG": sh(calls)},
                      "cmd_first.log", [fakebin])
    a = asked()
    new_venv = fhome / ".PeterPiper" / "venv"
    ok("G .command: a first start with an identical 4.3 install next door: that install is "
       "not used - the first-time text (once; later versions keep this install), a private "
       "Python is made in ~/.PeterPiper",
       rc == 0 and f"PeterPiper {XY} - first-time setup" in out and said not in out
       and "This happens only once" in out and "a new version does not install again" in out
       and "Already installed" not in out
       and re.search(r"-m venv --clear .*/\.PeterPiper/venv", a) is not None, f"rc={rc}")
    ok("G .command: ... its stamp is written there, and nothing is written into 4.3's folder",
       (new_venv / "installed_requirements.txt").is_file()
       and (new_venv / "installed_requirements.txt").read_bytes() == req
       and sorted(q.name for q in old.iterdir()) == ["bin", "installed_requirements.txt"]
       and sorted(q.name for q in (fhome / ".PeterPiperV4.3").iterdir()) == ["venv"])
    lone = base / "lone"
    lone.mkdir()
    shutil.copy2(CMD, lone / CMD.name)
    rc, out = run_cmd(bash, lone / CMD.name, {"PETERPIPER_HOME": sh(base / "h lone")},
                      "cmd_lone.log")
    ok("G .command alone (not unpacked): says to unpack the PeterPiper zip and to double-click "
       "PeterPiper.command in the folder PeterPiper",
       rc == 1 and "cannot start: the folder 'app'" in out and "PeterPiper zip file" in out
       and "PeterPiper.command there" in out and "PeterPiperV" not in out, f"rc={rc}")


# ===================================================================== H
def part_h():
    three = ("PeterPiper updates itself in this folder", "Your data is never touched",
             "kept in _update_backup")
    dlg = (REPO / "app" / "peterpiper" / "gui" / "updatedlg.py").read_text(encoding="utf-8")
    flat = re.sub(r'"\s*\n\s*f?"', "", dlg)                 # join the split string pieces
    ok("H the update window says: PeterPiper updates itself in this folder. Your data is never "
       "touched. The files that were replaced are kept in _update_backup. (static: its text)",
       all(s in flat for s in three) and "replaced, added or removed" in flat)
    ok("H ... and, when the package list changed, that the next start gets the packages "
       "(a few minutes, once)", "PACKAGES_NOTE" in dlg and "a few minutes, once" in flat
       and 'if p.get("packages")' in dlg)
    doc = (U.__doc__ or "")
    ok("H updater.py's top comment says the same and gives the order of an update",
       all(s in " ".join(doc.split()) for s in three) and "staging folder" in doc
       and "the two launchers come last" in " ".join(doc.split())
       and "A developer copy (a git checkout) is never changed" in doc)
    for name, path, mark in (("PeterPiper.bat", BAT, "rem"), ("PeterPiper.command", CMD, "#")):
        text = path.read_bytes().decode("ascii")
        head = " ".join(ln.strip()[len(mark):].strip() for ln in text.splitlines()[:70]
                        if ln.strip().lower().startswith(mark))
        ok(f"H {name}'s header says the same, names the one install folder and what the stamps "
           "are", all(s in head for s in three) and ".PeterPiper" in head
           and "is never used, copied or moved" in head and "installed_requirements" in head
           and "(a few minutes, once)" in head)
    net = [f.name for f in (REPO / "app" / "peterpiper").rglob("*.py")
           if f.name != "updater.py" and any(w in f.read_text(encoding="utf-8")
                                             for w in ("urllib", "socket", "http.client"))]
    ok("H the network is still used in updater.py only", not net, str(net))


# ===================================================================== I
def part_i():
    """4.3's message after it unpacked a newer version names PeterPiperV4.3.bat /
    .command: the zip has stand-ins of that name; and after an update PeterPiper
    opens again by itself."""
    z = BUILT.get("zip")
    if z is None:
        print("SKIP I (no zip was built in part A)")
        return
    names43 = ("PeterPiperV4.3.bat", "PeterPiperV4.3.command")
    with zipfile.ZipFile(z) as zz:
        sb = zz.read("PeterPiper/" + names43[0])
        ci = zz.getinfo("PeterPiper/" + names43[1])
        sc = zz.read(ci)
        zz.extractall(OUT / "i")
    dest = OUT / "i" / "PeterPiper"
    mark = U.STAND_IN_MARK.encode()
    ok("I the zip has the two files 4.3's message names (PeterPiperV4.3.bat / .command)",
       U.STAND_INS == names43)
    ok("I each is a few lines that only start the real launcher (.bat CRLF; .command LF, 0755)",
       mark in sb and mark in sc and b"PeterPiper.bat" in sb and b"PeterPiper.command" in sc
       and len(sb) < 1000 and len(sc) < 1000 and sb.count(b"\r\n") == sb.count(b"\n") > 0
       and b"\r" not in sc and sc.startswith(b"#!/bin/bash\n")
       and (ci.external_attr >> 16) & 0o777 == 0o755 and b"install" not in sb + sc)
    ok("I a fresh copy with the stand-ins in it is NOT taken for an older version (it is never "
       "offered for the Recycle Bin)", A._program_version(dest) is None
       and U.kind_of_install(dest) == "zip")
    p0 = U.plan(z, dest)
    gone = U.remove_stand_ins(dest)
    ok("I the first start removes them; the real launchers stay",
       sorted(gone) == sorted(names43) and not any((dest / n).exists() for n in names43)
       and all((dest / n).is_file() for n in U.LAUNCHERS), str(gone))
    p1 = U.plan(z, dest)
    ok("I an update in this folder never puts them back (nothing to do: same release)",
       p0["mode"] == p1["mode"] == "in_place" and not p0["new"] and not p0["changed"]
       and not p1["new"] and not p1["changed"] and not p1["removed"], str(p1)[:200])
    (dest / names43[0]).write_text("a file of my own with that name", encoding="utf-8")
    ok("I a file of that name that is not the stand-in is left alone",
       U.remove_stand_ins(dest) == [] and (dest / names43[0]).is_file())
    ok("I a developer copy is never changed", U.remove_stand_ins(REPO) == []
       and all((REPO / n).is_file() for n in names43))
    # ---- after an update PeterPiper opens again by itself
    from peterpiper import platforms as PL
    started = []
    mac = sys.platform == "darwin"
    real_open = PL.open_path
    old_env = os.environ.pop("PETERPIPER_NO_RESTART", None)
    PL.open_path = lambda path: started.append(str(path)) or True
    try:
        nothing = U.restart_if_asked()
        U.ask_restart(dest)
        first, second = U.restart_if_asked(), U.restart_if_asked()
        want = str(dest / U.LAUNCHERS[1 if mac else 0])
        ok("I after an update the launcher of the program folder is started - once, and only "
           "when an update asked for it", nothing is False and first is True and second is False
           and started == [want], str(started))
        os.environ["PETERPIPER_NO_RESTART"] = "1"
        U.ask_restart(dest)
        ok("I PETERPIPER_NO_RESTART=1: nothing is started", U.restart_if_asked() is False
           and len(started) == 1)
        U.ask_restart(OUT / "i" / "no such folder")
        os.environ.pop("PETERPIPER_NO_RESTART", None)
        ok("I a folder without a launcher: nothing is started, no error",
           U.restart_if_asked() is False and len(started) == 1)
    finally:
        PL.open_path = real_open
        if old_env is not None:
            os.environ["PETERPIPER_NO_RESTART"] = old_env
    dlg = (REPO / "app" / "peterpiper" / "gui" / "updatedlg.py").read_text(encoding="utf-8")
    prog = (REPO / "app" / "peterpiper" / "app.py").read_text(encoding="utf-8")
    flat = re.sub(r'"\s*\n\s*f?"', "", dlg)
    ok("I the update window: 'It closes now and opens again by itself' - no 'close it and start "
       "it again' left (static: its text and the two calls)",
       "It closes now and opens again by itself" in flat and "_restart(parent, folder)" in dlg
       and "_restart(parent, dest)" in dlg and "start it again to use" not in flat)
    ok("I the program starts the launcher as its very last step (after its windows are deleted) "
       "and removes the stand-ins when it starts",
       prog.index("delete_closed_windows()") < prog.index("updater.restart_if_asked()")
       and "updater.remove_stand_ins()" in prog)


def real_start(wait_s: float = 60.0) -> bool:
    """Start a launcher for real, the way PeterPiper opens again after an update
    (updater.restart_if_asked: as a double-click on it - Windows: cmd.exe, Mac:
    Terminal). The launcher here is a stand-in that only writes a file, in a folder
    with a space in its name. True when that file appeared."""
    folder = OUT / "j" / "real start" / "PeterPiper"
    mark = folder / "started.txt"
    if WIN:
        mk(folder / U.LAUNCHERS[0], b'@echo off\r\n> "%~dp0started.txt" echo started\r\n')
    else:
        mk(folder / U.LAUNCHERS[1],
           b'#!/bin/bash\necho started > "$(dirname "$0")/started.txt"\n').chmod(0o755)
    old_env = os.environ.pop("PETERPIPER_NO_RESTART", None)
    try:
        U.ask_restart(folder)
        if not U.restart_if_asked():
            return False
        end = time.time() + wait_s
        while time.time() < end and not mark.exists():
            time.sleep(0.2)
        return mark.exists()
    finally:
        if old_env is not None:
            os.environ["PETERPIPER_NO_RESTART"] = old_env


def part_j():
    """4.4: the copy that was updated opens no further window; the launchers wait a
    moment before they change packages after an update; the launcher really starts."""
    import types
    from peterpiper import app as PROGRAM
    folder = OUT / "j" / "PeterPiper"
    old_env = os.environ.get("PETERPIPER_NO_RESTART")
    os.environ["PETERPIPER_NO_RESTART"] = "1"          # nothing is started by these checks

    class UI:
        """run_loop's windows, made up: `update_in` says in which window the update is
        done; `leave` is what the analysis window leaves when it closes."""

        def __init__(self, update_in="", leave=None):
            self.calls, self.update_in, self.leave = [], update_in, dict(leave or {})

        def start(self, preload):
            self.calls.append("start")
            if len(self.calls) > 6:
                raise RuntimeError("the loop went on")
            if self.update_in == "start":
                U.ask_restart(folder)
            return types.SimpleNamespace(switch_user=False, open_run=None,
                                         result_tuple=("src", "exp", "s")), True

        def prepare(self, nd2):
            self.calls.append("prepare")
            return "src", "exp", "s"

        def analyse(self, src, exp, s, run):
            self.calls.append("analyse")
            if self.update_in == "analyse":
                U.ask_restart(folder)
            back = self.leave.pop("go_back", False)
            return types.SimpleNamespace(go_back=back, **self.leave), 0

        def pick_user(self):
            return True

        def error(self, *a):
            self.calls.append("error")

    try:
        usual = UI(leave={"go_back": True})
        PROGRAM.run_loop(usual)
        ok("J without an update 'Choose another file' goes back to the start window, as before",
           usual.calls == ["start", "analyse", "start", "analyse"], str(usual.calls))
        a = UI("analyse", {"go_back": True})
        ra = PROGRAM.run_loop(a)
        waits = PROGRAM.update_waits()
        U.restart_if_asked()
        ok("J updated in the analysis window: when that window closes this copy ends - it does "
           "not go back to the start window (its files on the disk are the new version's)",
           a.calls == ["start", "analyse"] and ra == 0 and waits, str(a.calls))
        b = UI("analyse", {"next_request": {"nd2": "next.nd2", "run": None}})
        PROGRAM.run_loop(b)
        U.restart_if_asked()
        ok("J ... and it does not open the next movie of a queue either",
           b.calls == ["start", "analyse"], str(b.calls))
        c = UI("start")
        rc = PROGRAM.run_loop(c)
        U.restart_if_asked()
        ok("J updated in the start window: no analysis window is opened after it",
           c.calls == ["start"] and rc == 0 and not PROGRAM.update_waits(), str(c.calls))
    finally:
        U.restart_if_asked()
        if old_env is None:
            os.environ.pop("PETERPIPER_NO_RESTART", None)
        else:
            os.environ["PETERPIPER_NO_RESTART"] = old_env
    bat = BAT.read_bytes().decode("utf-8")
    cmd = CMD.read_bytes().decode("utf-8")
    wait_bat = '"%SystemRoot%\\System32\\ping.exe" -n 4 127.0.0.1 >nul 2>&1\r\n:findpython'
    i = cmd.index("PeterPiper was updated - getting")
    ok("J (static) both launchers wait 3 seconds before they get packages after an update (the "
       "copy that is closing may still use them) - never at a usual start",
       wait_bat in bat and bat.index(":updatedtext") < bat.index(wait_bat)
       and bat.count("ping.exe") == 1
       and "        sleep 3\n    else\n" in cmd[i:cmd.index("first-time setup", i)]
       and len(re.findall(r"(?m)^\s*sleep 3$", cmd)) == 1)
    if WIN:
        ok("J run for real: after an update the launcher is started as by a double-click (a "
           "stand-in launcher that only writes a file; folder name with a space)", real_start())
        # the file 4.3's update message names, run for real in cmd.exe next to a made-up
        # PeterPiper.bat: it writes what it was given, removes the stand-in (as the
        # program does when it starts), says one more line and ends with its own code
        sf = OUT / "j" / "stand in & (x)" / "PeterPiper"
        standin = mk(sf / U.STAND_INS[0], (REPO / U.STAND_INS[0]).read_bytes())
        mk(sf / U.LAUNCHERS[0], b'@echo off\r\n> "%~dp0started.txt" echo started %*\r\n'
                                b'del "%~dp0PeterPiperV4.3.bat"\r\necho still running\r\nexit /b 7\r\n')
        p = subprocess.run(["cmd.exe", "/d", "/c", "call", str(standin), "one", "two words"],
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
        mark = sf / "started.txt"
        text = mark.read_text(encoding="mbcs", errors="replace").strip() if mark.exists() else ""
        said = (p.stdout + p.stderr).decode("mbcs", "replace").strip()
        ok("J run for real: PeterPiperV4.3.bat (the file 4.3's message names) hands its own "
           "window over to the PeterPiper.bat of its folder, with what it was given (folder "
           "name with a space, '&' and brackets)", text == 'started one "two words"', repr(text))
        ok("J ... in the SAME window, to the end: the launcher goes on after it removed the "
           "stand-in, and its exit code is the window's (no second window is opened - one "
           "opened with 'start' stays open as an empty prompt when PeterPiper is closed)",
           said == "still running" and p.returncode == 7 and not standin.exists()
           and "start " not in (REPO / U.STAND_INS[0]).read_text(encoding="utf-8").replace(
               '"start"', ""), (said, p.returncode))
    else:
        print("SKIP J the real start of a launcher (it opens a Terminal window on a Mac: run it "
              "with  python dev_tests/test_v44_onefolder.py --real-start)")


def main():
    if "--real-start" in sys.argv[1:]:
        done = real_start()
        print(("PASS " if done else "FAIL ") + "the launcher was started as by a double-click")
        return 0 if done else 1
    for part in (part_a, part_b, part_c, part_d, part_e, part_f, part_f2, part_g_static, part_g_bat,
                 part_g_command, part_h, part_i, part_j):
        try:
            part()
        except Exception as exc:                                   # noqa: BLE001
            import traceback
            traceback.print_exc()
            ok(f"{part.__name__} ran without an error", False, repr(exc))
    total = N[0] + len(FAILS)
    print(f"\n{N[0]} / {total} checks passed")
    if FAILS:
        print("  FAILED: " + "; ".join(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
