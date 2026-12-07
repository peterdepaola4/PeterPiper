"""
Developer test (not shipped): PeterPiper 4.0 part "launch" - ONE download for
Windows AND macOS (platforms.py, PeterPiper.bat, PeterPiper.command,
the uv fallback, build_zip.py, absorb.py on a Mac, updater.py with the one zip).
4.4 one folder: the launchers, the folder in the zip and the install folder carry no
version any more, and the launchers no longer reuse an older version's install (the
checks that pinned those are marked "# 4.4 one folder:"; dev_tests/test_v44_onefolder.py
has the new behaviour).

    python dev_tests/test_v40_launch.py

Runs on Windows, macOS and Linux (CI: .github/workflows/launchers.yml). Nothing
real is changed: every place is a fake folder under _out/v40_launch; no network
(the uv download is faked with a local file whose SHA-256 is wrong, so the
launchers must refuse it); no shortcut on the real Desktop; nothing to the real
Trash.

A) platforms.py with a faked system (TEST_HOOKS / arguments): names (Recycle Bin /
   Trash, Explorer / Finder, Ctrl -> Cmd), install / app-data / log folders and the
   private Python per system, long_path / plain_path, cloud_roots() on a fake
   Windows and a fake Mac home (Box, OneDrive, Google Drive incl. a drive letter,
   Dropbox incl. info.json, iCloud; order; nothing that does not exist; no
   duplicates), is_online_only() from faked file attributes (Windows
   RECALL_ON_DATA_ACCESS / RECALL_ON_OPEN / OFFLINE; Mac SF_DATALESS), the Mac
   wrapper app (Info.plist, start script with a tricky path, icon, never over a
   foreign PeterPiper.app), make_shortcuts (Windows: 3 .lnk through a fake writer;
   Mac: the app + Desktop alias), move_to_trash into a fake Trash.
B) absorb.py on a Mac: an older PeterPiper.app (from a .dmg) is found and goes
   whole to the (fake) Trash; the launcher's own wrapper app is never taken; a
   newer app -> nothing offered.
C) updater.py: the one zip for zip installs on both systems (4.3: the only
   download - a .dmg is never taken); a folder with only the .command is a
   zip install; the launcher's name per system; permissions from the zip are
   kept (posix only).
D) the .bat: CRLF; the uv pin (version + 64-hex SHA-256) and the question; the
   reuse list starts with 4.0; for real in cmd.exe (Windows only): a fake uv
   archive -> refused (SHA-256 differs), deleted, nothing run, the 'install
   Python yourself' help; 'no' -> the python.org help, nothing downloaded;
   install-only never asks. With a real uv at hand (4.5: _out/uvreal, made once
   with 'python dev_tests/get_real_uv.py', or the folder named in
   PETERPIPER_UVREAL - GitHub's uv job names its fresh install): uv's own Python
   is found by :uvfind in a folder with '&' and brackets.
E) the .command: LF only, #!/bin/bash, executable in git, bash -n, no bash-4-only
   features (macOS has bash 3.2); its functions sourced in bash: SHA-256 check
   (right / wrong / upper case), Python probe with fake Pythons (3.9 refused, 3.12
   taken), the fake uv archive refused and deleted; whole runs (any system, via
   PETERPIPER_ANY_SYSTEM): not unpacked, no Python + 'no', a fake uv archive;
   on Windows / Linux without that switch it says it is for macOS.
F) build_zip.py: one zip with both launchers, the .command 0755 and LF inside,
   the .bat CRLF, platforms.py inside, nothing from _out / dev_tests / logs /
   lab_paths.json; a missing .command stops the build.
G) the audit: no sys.platform / os.name / os.startfile / winreg / windll left in
   the launch part's own files outside platforms.py (and syscheck's elevation).
H) 4.3 takes over 4.2, 4.1 AND 4.0 (as 4.2 took over 4.1 and 4.0): APP_NAME
   PeterPiperV4.3 / 4.3.x; (until 4.3 both launchers reused an identical
   ~/.PeterPiperV4.2 install - 4.4: no reuse); absorb on a fake Mac with 4.0, 4.1 and
   4.2 finds all three (program folders via shortcuts_for.txt, their
   .PeterPiperV4.x), re-points the launcher-made ~/Applications/PeterPiper.app
   from 4.2's .command (and, on other fake Macs, from 4.1's / 4.0's) to 4.3's (a
   foreign target is left), moves their program files and private Pythons to
   the fake Trash and keeps the user's files; developer copies (.git) of 4.0,
   4.1 and 4.2 next to the program are left alone with the private Pythons
   they use (a wrapper app starting one is not re-pointed); a reused 4.2 venv
   is kept ("PeterPiper 4.3 uses it"); the updaters of 4.0.x, 4.1.x and 4.2.x
   see PeterPiperV4.3.zip as a new program folder; a release that still carries
   .dmg files gives the zip.
"""
from __future__ import annotations

import hashlib
import importlib.util
import os
import plistlib
import re
import shutil
import stat
import subprocess
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
OUT = REPO / "_out" / "v40_launch"
shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir(parents=True)
os.environ.setdefault("PETERPIPER_HOME", str(OUT / "home"))
sys.path.insert(0, str(REPO / "app"))

from peterpiper import absorb as A                                    # noqa: E402
from peterpiper import platforms as P                                 # noqa: E402
from peterpiper import updater as U                                   # noqa: E402

WIN = sys.platform == "win32"
BAT = REPO / "PeterPiper.bat"             # 4.4 one folder: no version in the names
CMD = REPO / "PeterPiper.command"         # 4.4 one folder:
N = [0]
FAILS = []


def ok(name, cond, extra=""):
    if cond:
        N[0] += 1
    else:
        FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra else ""), flush=True)


def mk(p: Path, data="x") -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, bytes):
        p.write_bytes(data)
    else:
        p.write_text(data, encoding="utf-8")
    return p


def mkdirs(*ps):
    for p in ps:
        Path(p).mkdir(parents=True, exist_ok=True)


# ===================================================================== A
def part_a():
    for sysn, trash, fm in (("win32", "Recycle Bin", "Explorer"), ("darwin", "Trash", "Finder"),
                            ("linux", "Trash", "the file manager")):
        ok(f"A {sysn}: '{trash}', '{fm}'",
           P.trash_name(sysn) == trash and P.file_manager_name(sysn) == fm)
    ok("A shortcut words: Ctrl+Z stays on Windows, Cmd+Z on a Mac (Qt maps the key itself)",
       P.key_text("Ctrl+Z", "win32") == "Ctrl+Z" and P.key_text("Ctrl+Z", "darwin") == "Cmd+Z")
    P.TEST_HOOKS["system"] = "darwin"
    try:
        ok("A TEST_HOOKS['system'] fakes the system for the functions",
           P.system() == "darwin" and P.trash_name() == "Trash" and U.launcher_name()
           == "PeterPiper.command")                      # 4.4 one folder: the name
    finally:
        P.TEST_HOOKS.clear()
    ok("A exactly one of IS_WIN / IS_MAC / IS_LINUX on this computer",
       int(P.IS_WIN) + int(P.IS_MAC) + int(P.IS_LINUX) == 1, P.SYSTEM)
    home = OUT / "fake home"
    ok("A app-data folder per system",
       P.app_data_dir("PeterPiper", "win32", {"LOCALAPPDATA": "C:/L"}, home) == Path("C:/L/PeterPiper")
       and P.app_data_dir("PeterPiper", "darwin", {}, home)
       == home / "Library" / "Application Support" / "PeterPiper"
       and P.app_data_dir("PeterPiper", "linux", {}, home) == home / ".local" / "share" / "PeterPiper")
    ok("A logs: ~/Library/Logs/PeterPiper on a Mac, PeterPiper data/logs elsewhere",
       P.logs_dir("darwin", home) == home / "Library" / "Logs" / "PeterPiper"
       and P.logs_dir("win32", home) == home / "PeterPiper data" / "logs")
    # 4.4 one folder: one install folder for every version, ~/.PeterPiper
    ok("A install folder: ~/.PeterPiper (4.4: the same for every version), or PETERPIPER_HOME",
       P.install_home(env={}, home=home) == home / ".PeterPiper"
       and P.install_home("PeterPiper", {"PETERPIPER_HOME": "X"}, home) == Path("X"))
    ok("A private Python: Scripts\\pythonw.exe on Windows, bin/python on a Mac",
       P.venv_python(Path("v"), True, "win32") == Path("v/Scripts/pythonw.exe")
       and P.venv_python(Path("v"), True, "darwin") == Path("v/bin/python"))
    lp = P.long_path(str(OUT / "a"))
    ok("A long_path: \\\\?\\ form on Windows only; plain_path gives the path back",
       (lp.startswith("\\\\?\\") if WIN else lp == str(OUT / "a"))
       and P.plain_path(lp) == (os.path.abspath(str(OUT / "a")) if WIN else str(OUT / "a")))
    ok("A long_paths_enabled: a yes/no on Windows, None elsewhere",
       (P.long_paths_enabled() in (True, False, None)) if WIN else P.long_paths_enabled() is None)

    # ---- cloud roots: a fake Windows home
    wh = OUT / "win home"
    gdrive = OUT / "G drive"
    od_env = wh / "OneDrive - Contoso Lab"
    mkdirs(wh / "Box", od_env, wh / "OneDrive", gdrive / "My Drive", gdrive / "Shared drives",
           wh / "Dropbox (Lab)", wh / "iCloudDrive", wh / "Documents")
    elsewhere = OUT / "elsewhere" / "Dropbox"
    mkdirs(elsewhere)
    mk(wh / "AppData" / "Local" / "Dropbox" / "info.json",
       '{"personal": {"path": "%s"}}' % str(elsewhere).replace("\\", "\\\\"))
    env = {"OneDriveCommercial": str(od_env), "OneDrive": str(od_env),
           "LOCALAPPDATA": str(wh / "AppData" / "Local"),
           "OneDriveConsumer": str(wh / "no such folder")}
    roots = P.cloud_roots("win32", wh, env, drives=[str(gdrive) + os.sep])
    svc = [s for s, _p in roots]
    paths = [Path(p) for _s, p in roots]
    ok("A cloud_roots (Windows): Box, OneDrive (variable + folder), Google Drive (drive: My "
       "Drive + Shared drives), Dropbox (folder + info.json), iCloud - in that order",
       svc == ["Box", "OneDrive", "OneDrive", "Google Drive", "Google Drive", "Dropbox",
               "Dropbox", "iCloud Drive"], str(svc))
    ok("A ... no duplicates (one OneDrive folder named twice), nothing that does not exist",
       len(set(paths)) == len(paths) and all(p.is_dir() for p in paths)
       and wh / "no such folder" not in paths and od_env in paths and elsewhere in paths)
    # ---- cloud roots: a fake Mac home
    mh = OUT / "mac home"
    cs = mh / "Library" / "CloudStorage"
    mkdirs(cs / "Box-Box", cs / "OneDrive-Personal", cs / "OneDrive-ContosoLab",
           cs / "GoogleDrive-someone@example.org" / "My Drive", cs / "Dropbox",
           mh / "Library" / "Mobile Documents" / "com~apple~CloudDocs")
    roots = P.cloud_roots("darwin", mh, {}, drives=[])
    svc = [s for s, _p in roots]
    ok("A cloud_roots (Mac): ~/Library/CloudStorage Box-Box, OneDrive-*, GoogleDrive-*/My Drive, "
       "Dropbox, iCloud Drive (Mobile Documents)",
       svc == ["Box", "OneDrive", "OneDrive", "Google Drive", "Dropbox", "iCloud Drive"]
       and str(cs / "GoogleDrive-someone@example.org" / "My Drive") in [p for _s, p in roots],
       str(svc))
    ok("A cloud_roots on this computer answers (never raises)", isinstance(P.cloud_roots(), list))

    # ---- online-only files from faked attributes
    def fake(**kw):
        return lambda _p: SimpleNamespace(**kw)

    def boom(_p):
        raise OSError("gone")
    win_cases = [(0x400000, True), (0x40000, True), (0x1000, True), (0x20, False), (0, False)]
    ok("A is_online_only (Windows): RECALL_ON_DATA_ACCESS / RECALL_ON_OPEN / OFFLINE -> yes; "
       "ARCHIVE / nothing -> no",
       all(P.is_online_only("f", "win32", fake(st_file_attributes=a)) is want
           for a, want in win_cases))
    ok("A is_online_only (Mac): SF_DATALESS in st_flags -> yes; other flags -> no; Linux -> no; "
       "a missing file -> no",
       P.is_online_only("f", "darwin", fake(st_flags=0x40000000))
       and not P.is_online_only("f", "darwin", fake(st_flags=0x20))
       and not P.is_online_only("f", "linux", fake(st_flags=0x40000000))
       and not P.is_online_only("f", "darwin", boom))

    # ---- the Mac wrapper app
    apps = OUT / "Applications & (test)"
    launcher = OUT / "Lab's PeterPiper" / "PeterPiper.command"   # 4.4 one folder: the name
    icns = REPO / "app" / "peterpiper" / "assets" / "PeterPiper.icns"
    app = P.write_mac_app(apps, launcher, icns, "4.0.0")
    info = plistlib.loads((app / "Contents" / "Info.plist").read_bytes()) if app else {}
    ok("A Mac app: Info.plist (name, executable, icon, version, its own mark)",
       app is not None and info.get("CFBundleExecutable") == "PeterPiper"
       and info.get("CFBundleIconFile") == "PeterPiper" and info.get("CFBundleShortVersionString")
       == "4.0.0" and info.get(P.MAC_MARK) == str(launcher) and info.get("CFBundlePackageType")
       == "APPL" and (app / "Contents" / "Resources" / "PeterPiper.icns").read_bytes()
       == icns.read_bytes(), str(info)[:200])
    script = (app / "Contents" / "MacOS" / "PeterPiper").read_bytes() if app else b""
    ok("A ... start script: bash, LF only, the launcher path safely quoted (a ' in it), "
       "a plain message when the folder moved",
       script.startswith(b"#!/bin/bash\n") and b"\r" not in script
       and ("L='" + str(launcher).replace("'", "'\\''") + "'").encode() in script
       and b"display alert" in script and b"PETERPIPER_FROM_APP=1" in script)
    if not WIN:
        ok("A ... start script is executable (0755)",
           stat.S_IMODE((app / "Contents" / "MacOS" / "PeterPiper").stat().st_mode) == 0o755)
    ok("A ... it is recognised as the launcher's own app; made again over itself",
       P.is_our_mac_app(app) and P.write_mac_app(apps, launcher, None, "4.0.1") == app
       and P.mac_app_version(app) == "4.0.1")
    foreign = OUT / "Apps2" / "PeterPiper.app"
    mk(foreign / "Contents" / "Info.plist",
       plistlib.dumps({"CFBundleName": "PeterPiper", "CFBundleShortVersionString": "1.2.0"}))
    ok("A ... never over a PeterPiper.app it did not make (an older .dmg app)",
       P.write_mac_app(foreign.parent, launcher, None, "4.0.0") is None
       and P.mac_app_version(foreign) == "1.2.0")
    bash = find_bash()
    if bash:
        r = subprocess.run([bash, "-n", str(app / "Contents" / "MacOS" / "PeterPiper")],
                           capture_output=True, text=True)
        ok("A ... start script passes bash -n", r.returncode == 0, r.stderr[:200])
    # ---- shortcuts
    calls = []
    # 4.4 one folder: the name (two lines)
    made = P.make_shortcuts(OUT / "prog" / "PeterPiper.bat", None, "4.0.0", sysn="win32",
                            writer=lambda lnk, tgt, ico, desc: calls.append((lnk, tgt, desc)) or True)
    ok("A make_shortcuts (Windows, fake writer): PeterPiper.lnk next to the .bat (+ Desktop / "
       "Start menu where Windows has them), all starting the .bat",
       calls and calls[0][0] == OUT / "prog" / "PeterPiper.lnk"
       and all(c[1] == OUT / "prog" / "PeterPiper.bat" and c[0].name == "PeterPiper.lnk"
               for c in calls) and len(made) == len(calls) and "4.0.0" in calls[0][2],
       str([str(c[0]) for c in calls]))
    mhome = OUT / "mac user"
    mkdirs(mhome / "Desktop")
    made = P.make_shortcuts(launcher, icns, "4.0.0", sysn="darwin", home=mhome)
    want_app = mhome / "Applications" / "PeterPiper.app"
    sym_ok = (mhome / "Desktop" / "PeterPiper").is_symlink()
    ok("A make_shortcuts (Mac): ~/Applications/PeterPiper.app" +
       (" + Desktop alias" if sym_ok or not WIN else " (Desktop alias: no symlink right here)"),
       want_app in made and P.is_our_mac_app(want_app) and (sym_ok or WIN), str(made))
    ok("A make_shortcuts on Linux makes nothing", P.make_shortcuts(launcher, sysn="linux") == [])
    # ---- the Trash (fake home; never the real one)
    th = OUT / "trash home"
    f1, f2 = mk(OUT / "junk" / "old.txt", "1"), mk(OUT / "junk2" / "old.txt", "2")
    r1 = P.move_to_trash(f1, "linux", th, native=lambda p: None)
    r2 = P.move_to_trash(f2, "linux", th, native=lambda p: None)
    tr = th / ".local" / "share" / "Trash" / "files"
    ok("A move_to_trash: into the Trash folder, a second one with the same name kept apart",
       r1 == "" and r2 == "" and not f1.exists() and (tr / "old.txt").read_text() == "1"
       and (tr / "old.txt 2").read_text() == "2")
    f3 = mk(OUT / "junk3" / "x.txt")
    r3 = P.move_to_trash(f3, "darwin", th, native=lambda p: (p.unlink(), True)[1])
    ok("A move_to_trash (Mac): macOS' own Move to Trash is used when it works",
       r3 == "" and not f3.exists() and not (th / ".Trash" / "x.txt").exists())
    f4 = mk(OUT / "junk4" / "y.txt")
    r4 = P.move_to_trash(f4, "darwin", th, native=lambda p: None)
    ok("A ... and ~/.Trash when it cannot be used", r4 == "" and (th / ".Trash" / "y.txt").exists())
    ok("A move_to_trash of something already gone: nothing to do",
       P.move_to_trash(OUT / "nothing here", "linux", th) == "")


# ===================================================================== B
def part_b():
    base = OUT / "absorb mac"
    profile, data = base / "Users" / "you", base / "data"
    apps1, apps2 = base / "Applications", base / "Users" / "you" / "Applications"
    mkdirs(profile, data)
    old = apps1 / "PeterPiper.app"
    mk(old / "Contents" / "Info.plist", plistlib.dumps(
        {"CFBundleName": "PeterPiper", "CFBundleShortVersionString": "1.2.0",
         "CFBundleIdentifier": "io.github.example.peterpiper"}))
    mk(old / "Contents" / "MacOS" / "PeterPiper", "binary")
    P.write_mac_app(apps2, base / "PeterPiperV4.0" / "PeterPiperV4.0.command", None, "4.0.0")
    pl = A.Places(profile=profile, program=None, data=data, app_dirs=[apps1, apps2],
                  running=(4, 0))
    found = A.find(pl)
    ok("B Mac: the older PeterPiper.app (1.2 from a .dmg) is found; the launcher's own app is not",
       len(found) == 1 and found[0].version == (1, 2) and found[0].apps == [old],
       str(found))
    p = A.plan(found[0]) if found else A.Plan()
    ok("B ... absorbing moves the WHOLE .app bundle", p.remove == [old], str(p.remove))
    moved = []
    out = A.absorb(found[0], pl, recycler=lambda i: moved.append(i) or "",
                   checker=lambda i: "") if found else None
    ok("B ... to the (fake) Trash; the launcher's app stays",
       out is not None and moved == [old] and not out.problem
       and (apps2 / "PeterPiper.app").exists(), str(moved))
    ok("B a NEWER PeterPiper.app on the Mac -> nothing offered",
       A.find(A.Places(profile=profile, program=None, data=data, app_dirs=[apps1],
                       running=(1, 1))) == [])
    ok("B mac_app_version: a non-PeterPiper app -> None",
       A.mac_app_version(mk(base / "Other.app" / "Contents" / "Info.plist",
                            plistlib.dumps({"CFBundleName": "Other",
                                            "CFBundleShortVersionString": "2.0"})).parents[1])
       is None)


# ===================================================================== C
def part_c():
    rel = {"assets": [{"name": "PeterPiperV4.3.zip"},
                      {"name": "PeterPiper-4.3.0-macOS-AppleChip.dmg"},
                      {"name": "PeterPiper-4.3.0-macOS-Intel.dmg"}]}
    ok("C a zip install (Windows OR Mac) takes the one zip",
       U.pick_asset(rel, "zip")["name"] == "PeterPiperV4.3.zip")
    # 4.3 (changed on purpose): no separate Mac app any more - only the zip is taken
    ok("C 4.3: a .dmg is never taken (the zip, whatever else a release carries)",
       U.pick_asset(rel)["name"] == "PeterPiperV4.3.zip"
       and U.pick_asset({"assets": rel["assets"][1:]}) is None)
    ok("C 4.3: the kinds of install are zip / developer / unknown (no 'mac_app')",
       U.kind_of_install(OUT / "no such folder") == "unknown"
       and not hasattr(sys, "frozen"))
    # 4.4 one folder: the launchers are PeterPiper.bat / PeterPiper.command; a folder
    # of 4.0 - 4.3 (PeterPiperV<x.y>.command) is still known as a zip install
    f = OUT / "zip only command"
    mk(f / "app" / "peterpiper" / "__init__.py")
    mk(f / "PeterPiper.command", "#!/bin/bash\n")
    f43 = OUT / "zip only command 4.3"
    mk(f43 / "app" / "peterpiper" / "__init__.py")
    mk(f43 / "PeterPiperV4.3.command", "#!/bin/bash\n")
    ok("C a folder with only the .command (and app/) is a zip install (4.4's name and 4.3's)",
       U.kind_of_install(f) == "zip" and U.kind_of_install(f43) == "zip")
    ok("C the launcher's name per system (4.4: no version in it)",
       U.launcher_name("win32") == "PeterPiper.bat"
       and U.launcher_name("darwin") == "PeterPiper.command")
    # permissions kept through an update (posix; Windows has none to keep)
    z = OUT / "upd.zip"
    with zipfile.ZipFile(z, "w") as zz:
        for name, mode in (("PeterPiper/PeterPiper.command", 0o100755),
                           ("PeterPiper/app/requirements.txt", 0o100644),
                           ("PeterPiper/app/peterpiper/__init__.py", 0o100644)):
            zi = zipfile.ZipInfo(name)
            zi.create_system = 3
            zi.external_attr = mode << 16
            zz.writestr(zi, "#!/bin/bash\necho new\n" if name.endswith(".command") else "x\n")
    ok("C zip_mode reads the stored permissions",
       U.zip_mode(zipfile.ZipFile(z).getinfo("PeterPiper/PeterPiper.command")) == 0o755)
    inst = OUT / "inst" / "PeterPiper"
    mk(inst / "app" / "requirements.txt", b"x\n")
    mk(inst / "app" / "peterpiper" / "__init__.py", b"y\n")
    mk(inst / "PeterPiper.command", b"#!/bin/bash\necho old\n")
    if not WIN:
        os.chmod(inst / "PeterPiper.command", 0o644)           # the zip's 0755 must win
    p = U.plan(z, inst)
    r = U.apply_in_place(z, inst, p)
    good = p["mode"] == "in_place" and "PeterPiper.command" in r["replaced"]
    if not WIN:
        good = good and stat.S_IMODE((inst / "PeterPiper.command").stat().st_mode) == 0o755
    ok("C an in-place update replaces the .command" + ("" if WIN else " and keeps it executable"),
       good, str(r))
    mkdirs(OUT / "inst2" / "old")
    dest = U.unpack_new_folder(z, OUT / "inst2" / "old")
    good = (dest / "PeterPiper.command").is_file()
    if not WIN:
        good = good and os.access(dest / "PeterPiper.command", os.X_OK)
    ok("C a new-folder update unpacks the .command" + ("" if WIN else " executable"), good)


# ===================================================================== D
def bat_text() -> str:
    return BAT.read_bytes().decode("ascii")


def mini_copy(dest: Path, launcher: Path) -> Path:
    mkdirs(dest / "app")
    shutil.copy2(launcher, dest / launcher.name)
    for f in ("PeterPiper.py", "requirements.txt", "requirements-compatible.txt",
              "install_progress.py"):
        shutil.copy2(REPO / "app" / f, dest / "app" / f)
    # 4.4 one folder: the launchers read the version they show from the program
    mkdirs(dest / "app" / "peterpiper")
    shutil.copy2(REPO / "app" / "peterpiper" / "__init__.py",
                 dest / "app" / "peterpiper" / "__init__.py")
    shutil.copytree(REPO / "app" / "peterpiper" / "assets",
                    dest / "app" / "peterpiper" / "assets", dirs_exist_ok=True)
    return dest / launcher.name


def run_bat(bat: Path, env_extra: dict, log: str):
    sys32 = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PETERPIPER_", "UV_"))}
    env.update({"PATH": sys32, "PETERPIPER_INSTALL_ONLY": "1", "PETERPIPER_NO_SHORTCUTS": "1"})
    env.update(env_extra)
    p = subprocess.run(["cmd.exe", "/d", "/c", "call", str(bat)], env=env,
                       stdin=subprocess.DEVNULL, capture_output=True, timeout=300)
    out = (p.stdout + p.stderr).decode("mbcs", "replace")
    (OUT / log).write_text(out, encoding="utf-8")
    return p.returncode, out


def part_d():
    raw = BAT.read_bytes()
    ok("D the .bat keeps CRLF line endings only", raw.count(b"\r\n") == raw.count(b"\n") > 0)
    bat = bat_text()
    ver = re.search(r'set "PPUV_VERSION=([^"]+)"', bat)
    sha = re.search(r'set "PPUV_SHA256=([0-9a-f]+)"', bat)
    ok("D uv is PINNED: an exact version and the 64-hex SHA-256 of its Windows zip",
       ver and re.fullmatch(r"\d+\.\d+\.\d+", ver.group(1)) and sha and len(sha.group(1)) == 64)
    cmd = CMD.read_text(encoding="ascii")
    ok("D the .bat and the .command pin the SAME uv version and Python",
       ver and f'PPUV_VERSION="{ver.group(1)}"' in cmd and 'PPUV_PY="3.11"' in cmd
       and 'set "PPUV_PY=3.11"' in bat)
    ok("D the question, word for word, in both launchers",
       all("PeterPiper needs Python 3.11+. Download it automatically now" in t
           and "(about 40 MB, from the official uv / python-build-standalone releases)?" in t
           and "[Y/n]" in t for t in (bat, cmd)))
    ok("D Windows download: PowerShell Invoke-WebRequest + Get-FileHash SHA256, wrong hash -> "
       "deleted, exit 3",
       "Invoke-WebRequest" in bat and "Get-FileHash -Algorithm SHA256" in bat
       and "Remove-Item -LiteralPath $env:PP_UV_FILE" in bat and "exit 3" in bat)
    ok("D uv adds no registry entry and nothing to PATH; its own folders only",
       "--no-bin --no-registry" in bat and 'UV_PYTHON_INSTALL_DIR=%HOME_DIR%\\python' in bat
       and "UV_NO_CONFIG=1" in bat)
    own = re.findall(r'set "(UV_[A-Z_]+)=', bat)
    ok("D the launcher's own variables never start with UV_ (:uvenv clears those)",
       set(own) <= {"UV_PYTHON_INSTALL_DIR", "UV_PYTHON_BIN_DIR", "UV_CACHE_DIR", "UV_NO_CONFIG",
                    "UV_PYTHON_PREFERENCE"}, str(own))
    # 4.4 one folder: no reuse list any more (one install for every version)
    ok("D 4.4: no reuse list - an older version's install is never looked at",
       "for %%P in (" not in bat and "\\.PeterPiperV4.2" not in "\n".join(
           ln for ln in bat.splitlines() if not ln.lower().startswith("rem")))
    ok("D --selftest: runs the self-test in the window, never asks",
       'if /i "%~1"=="--selftest" set "SELFTEST=1"' in bat and ":selftest" in bat
       and "if defined SELFTEST set \"NOASK=1\"" in bat)
    if not WIN:
        return
    base = OUT / "bat uv & (test)"
    bat_copy = mini_copy(base / "prog", BAT)
    fake = mk(base / "fake uv.zip", os.urandom(4096))
    home = base / "home"
    rc, out = run_bat(bat_copy, {"PETERPIPER_HOME": str(home), "PETERPIPER_USE_UV": "1",
                                 "PETERPIPER_UV_FILE": str(fake)}, "bat_uv_fake.log")
    ok("D real cmd.exe: a fake uv archive -> 'NOT the published uv release', deleted, nothing run",
       rc == 1 and "NOT the published uv release" in out and "deleted and nothing was run" in out
       and not (home / "uv" / "uv.exe").exists()
       and not (home / "uv" / "uv-x86_64-pc-windows-msvc.zip").exists(), f"rc={rc}")
    ok("D ... then the 'install Python yourself' help (python.org)",
       "could not be downloaded automatically" in out and "python.org/downloads/windows" in out)
    ok("D ... the original file is untouched", fake.exists() and fake.stat().st_size == 4096)
    rc, out = run_bat(bat_copy, {"PETERPIPER_HOME": str(base / "home2"), "PETERPIPER_UV": "no"},
                      "bat_uv_no.log")
    ok("D real cmd.exe: no Python, answer 'no' -> the python.org help, nothing downloaded",
       rc == 1 and "Python is not installed" in out and "Getting Python with uv" not in out
       and not (base / "home2" / "uv").exists(), f"rc={rc}")
    rc, out = run_bat(bat_copy, {"PETERPIPER_HOME": str(base / "home3")}, "bat_uv_noask.log")
    ok("D install-only (nobody to answer): no question, no download",
       rc == 1 and "Download it automatically now" not in out
       and "Getting Python with uv" not in out, f"rc={rc}")
    # 4.5: a folder holding uv\uv.exe and python\ - made by get_real_uv.py, or a
    # launcher's install folder after PETERPIPER_USE_UV=1 (named by the variable)
    real = Path(os.environ.get("PETERPIPER_UVREAL") or REPO / "_out" / "uvreal")
    if (real / "uv" / "uv.exe").exists() and (real / "python").is_dir():
        d = OUT / "uv found & (x)"
        mkdirs(d / "uv")
        shutil.copy2(real / "uv" / "uv.exe", d / "uv" / "uv.exe")
        shutil.copytree(real / "python", d / "python")
        vers = sorted(p.name.split("-")[1] for p in (d / "python").glob("cpython-*.*.*-*"))
        mm = ".".join(vers[0].split(".")[:2]) if vers else "3.11"
        b = bat_text()
        r = b[b.index("\r\n:uvenv\r\n") + 2:b.index("\r\nrem ---- 4.0 helper: no suitable Python")]
        t = b[b.index("\r\n:trypy\r\n") + 2:b.index("\r\nrem ---- helper: pip install")]
        h = "\r\n".join(["@echo off", "setlocal DisableDelayedExpansion",
                         f'set "HOME_DIR={d}"', 'set "UVEXE=%HOME_DIR%\\uv\\uv.exe"',
                         f'set "PPUV_PY={mm}"', 'set "PY="', "call :uvfind",
                         "if defined PY call %PY% -c \"print('FOUND')\"",
                         'echo "PPUV_PY=%PPUV_PY%"', "exit /b 0", ""]) + "\r\n" + r + "\r\n" + t
        hb = OUT / "uvfind.bat"
        hb.write_bytes(h.encode("mbcs"))
        p = subprocess.run(["cmd.exe", "/d", "/c", "call", str(hb)], capture_output=True,
                           stdin=subprocess.DEVNULL, timeout=120)
        o = (p.stdout + p.stderr).decode("mbcs", "replace")
        ok(f"D (real uv from the manual run) :uvfind finds uv's Python {mm} in a folder with "
           "'&' and brackets; its own settings survive", "FOUND" in o
           and f'"PPUV_PY={mm}"' in o, o[-300:])
    else:
        print("SKIP D real uv (no real uv on this computer: run  python dev_tests/get_real_uv.py  "
              "once - it downloads about 40 MB)")


# ===================================================================== E
def find_bash():
    if not WIN:
        return shutil.which("bash")
    for c in (r"C:\Program Files\Git\bin\bash.exe", r"C:\Program Files\Git\usr\bin\bash.exe"):
        if os.path.exists(c):
            return c
    w = shutil.which("bash")
    return w if w and "system32" not in w.lower() else None


def posix(p) -> str:
    return str(p).replace("\\", "/")


def run_bash(bash, script: str, env_extra: dict, log: str):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PETERPIPER_", "UV_"))}
    env.update(env_extra)
    p = subprocess.run([bash, "-c", script], env=env, stdin=subprocess.DEVNULL,
                       capture_output=True, timeout=300)
    out = (p.stdout + p.stderr).decode("utf-8", "replace")
    (OUT / log).write_text(out, encoding="utf-8")
    return p.returncode, out


def part_e():
    raw = CMD.read_bytes()
    ok("E the .command: #!/bin/bash, LF line endings only", raw.startswith(b"#!/bin/bash\n")
       and b"\r" not in raw)
    try:
        mode = subprocess.run(["git", "-C", str(REPO), "ls-files", "-s", CMD.name],
                              capture_output=True, text=True).stdout.split(" ")[0]
    except OSError:
        mode = ""
    ok("E ... executable in git (100755)", mode == "100755", mode)
    attrs = (REPO / ".gitattributes").read_text(encoding="utf-8")
    ok("E ... .gitattributes keeps it LF on every checkout", "*.command text eol=lf" in attrs)
    code = "\n".join(ln for ln in raw.decode("ascii").splitlines() if not ln.lstrip().startswith("#"))
    bad = [p for p in (r"declare -A", r"\bmapfile\b", r"\breadarray\b", r"\$\{[A-Za-z_]+,,",
                       r"\$\{[A-Za-z_]+\^\^", r"\|&", r"&>>", r"\bcoproc\b", r"\bglobstar\b")
           if re.search(p, code)]
    ok("E ... no bash-4-only features (macOS ships bash 3.2)", not bad, str(bad))
    # 4.4 one folder: ~/.PeterPiper/venv (PP_NAME is "PeterPiper")
    ok("E ... Mac parts: curl https-only, shasum -a 256, ~/.PeterPiper/venv, quarantine "
       "removed after a start, ~/Applications app via platforms.py, Apple's python3 never used",
       "--proto '=https'" in code and "shasum -a 256" in code and 'HOME_DIR="$HOME/.$PP_NAME"'
       in code and 'PP_NAME="PeterPiper"' in code and "xattr -dr com.apple.quarantine" in code and "platforms.py\" shortcuts" in code
       and "/usr/bin/*) ;;" in code)
    bash = find_bash()
    if not bash:
        print("SKIP E bash runs (no bash on this computer)")
        return
    r = subprocess.run([bash, "-n", str(CMD)], capture_output=True, text=True)
    ok("E bash -n: no syntax error", r.returncode == 0, r.stderr[:300])
    src = f'PETERPIPER_SOURCE_ONLY=1 source "{posix(CMD)}"; '
    f = mk(OUT / "sha test.bin", b"PeterPiper" * 1000)
    good = hashlib.sha256(f.read_bytes()).hexdigest()
    rc, out = run_bash(bash, src + f'pp_verify_sha256 "{posix(f)}" {good}; echo A=$?; '
                       f'pp_verify_sha256 "{posix(f)}" {good.upper()}; echo B=$?; '
                       f'pp_verify_sha256 "{posix(f)}" {"0" * 64}; echo C=$?; '
                       f'pp_verify_sha256 "{posix(OUT / "missing")}" {good}; echo D=$?',
                       {}, "cmd_sha.log")
    ok("E SHA-256 check: right -> ok, UPPER case -> ok, wrong -> refused, missing file -> refused",
       "A=0" in out and "B=0" in out and "C=1" in out and "D=1" in out, out[-200:])
    fb = OUT / "fakebin"
    mk(fb / "old3.9", '#!/bin/bash\n[ "$1" = --version ] && { echo "Python 3.9.6"; exit 0; }\nexit 1\n')
    mk(fb / "good3.12", '#!/bin/bash\n[ "$1" = --version ] && { echo "Python 3.12.4"; exit 0; }\n'
       'exit 0\n')
    for n in ("old3.9", "good3.12"):
        os.chmod(fb / n, 0o755)
    rc, out = run_bash(bash, src + f'PY=; ANYPY=; pp_trypy "{posix(fb / "old3.9")}"; '
                       'echo "PY=[$PY] ANY=[$ANYPY]"; '
                       f'pp_trypy "{posix(fb / "good3.12")}"; echo "PY2=[$PY]"', {}, "cmd_trypy.log")
    ok("E Python probe: 3.9 is noted but not used; a 64-bit 3.12 is used",
       f"PY=[] ANY=[{posix(fb / 'old3.9')}]" in out and f"PY2=[{posix(fb / 'good3.12')}]" in out,
       out[-300:])
    hd = OUT / "cmd uv home"
    fake = mk(OUT / "fake uv.tar.gz", os.urandom(2048))
    rc, out = run_bash(bash, src + f'HOME_DIR="{posix(hd)}"; UVEXE="$HOME_DIR/uv/uv"; PY=; '
                       'pp_uv_get; echo RC=$?',
                       {"PETERPIPER_UV_FILE": posix(fake)}, "cmd_uvfake.log")
    ok("E a fake uv archive -> refused (SHA-256 differs), deleted, uv not run (code 3)",
       "RC=3" in out and "NOT the published uv release" in out and "nothing was run" in out
       and not list((hd / "uv").glob("*.tar.gz")) and not (hd / "uv" / "uv").exists(), out[-300:])
    # whole runs (PETERPIPER_ANY_SYSTEM lets the Mac launcher's logic run here)
    if sys.platform != "darwin":
        rc, out = run_bash(bash, f'bash "{posix(CMD)}"', {"PETERPIPER_HOME": posix(OUT / "h0")},
                           "cmd_notmac.log")
        ok("E not a Mac -> 'is for macOS ... double-click the .bat', exit 1",
           # 4.4 one folder: the name
           rc == 1 and "is for macOS" in out and "PeterPiper.bat" in out, f"rc={rc}")
    lone = OUT / "cmd lone"
    mkdirs(lone)
    shutil.copy2(CMD, lone / CMD.name)
    any_sys = {"PETERPIPER_ANY_SYSTEM": "1", "PETERPIPER_INSTALL_ONLY": "1",
               "PETERPIPER_NO_SHORTCUTS": "1",
               # a real Mac has Python in the usual install folders: look on PATH only
               "PETERPIPER_PATH_ONLY": "1"}
    rc, out = run_bash(bash, f'bash "{posix(lone / CMD.name)}"',
                       dict(any_sys, PETERPIPER_HOME=posix(OUT / "h1")), "cmd_lone.log")
    ok("E the .command alone (not unpacked) -> how to unpack, exit 1",
       rc == 1 and "cannot start: the folder 'app'" in out, f"rc={rc}")
    copy = mini_copy(OUT / "cmd copy & (x)", CMD)
    nopath = "/usr/bin:/bin"
    rc, out = run_bash(bash, f'PATH={nopath}; bash "{posix(copy)}"',
                       dict(any_sys, PETERPIPER_HOME=posix(OUT / "h2"), PETERPIPER_UV="no"),
                       "cmd_nopython.log")
    ok("E no Python + 'no' -> python.org help (macOS link), nothing downloaded, exit 1",
       rc == 1 and "first-time setup" in out and "python.org/downloads/macos" in out
       and "Getting Python with uv" not in out and not (OUT / "h2" / "uv").exists(), f"rc={rc}")
    rc, out = run_bash(bash, f'PATH={nopath}; bash "{posix(copy)}"',
                       dict(any_sys, PETERPIPER_HOME=posix(OUT / "h3")), "cmd_noask.log")
    ok("E install-only without an answer: no question, no download",
       rc == 1 and "Download it automatically now" not in out
       and "Getting Python with uv" not in out, f"rc={rc}")
    rc, out = run_bash(bash, f'PATH={nopath}; bash "{posix(copy)}"',
                       dict(any_sys, PETERPIPER_HOME=posix(OUT / "h4"), PETERPIPER_USE_UV="1",
                            PETERPIPER_UV_FILE=posix(fake)), "cmd_uvrun.log")
    ok("E whole run, uv with a fake archive -> refused, then 'install Python yourself', exit 1",
       rc == 1 and "NOT the published uv release" in out
       and "could not be downloaded automatically" in out, f"rc={rc}")


# ===================================================================== F
def part_f():
    spec = importlib.util.spec_from_file_location("build_zip", REPO / "build" / "build_zip.py")
    bz = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bz)
    tracked = bz.git_tracked() or set()
    # 4.4 one folder: the names in the zip (the top folder and both launchers)
    if "PeterPiper.command" not in tracked or "app/peterpiper/platforms.py" not in tracked:
        print("SKIP F (the launch files are not committed / added to git yet)")
        return
    z = bz.build(OUT / "zip", force=True)
    with zipfile.ZipFile(z) as zz:
        names = zz.namelist()
        ci = zz.getinfo("PeterPiper/PeterPiper.command")
        cmd, bat = zz.read(ci), zz.read("PeterPiper/PeterPiper.bat")
    ok("F one zip (PeterPiperV<x.y>.zip), both launchers inside the folder PeterPiper",
       "PeterPiper/PeterPiper.bat" in names and "PeterPiper/PeterPiper.command" in names
       and re.fullmatch(r"PeterPiperV\d+\.\d+\.zip", z.name) is not None, z.name)
    ok("F the .command: 0755 (unix) in the zip entry, LF only; the .bat CRLF",
       ci.create_system == 3 and (ci.external_attr >> 16) & 0o777 == 0o755 and b"\r" not in cmd
       and bat.count(b"\r\n") == bat.count(b"\n"), oct(ci.external_attr >> 16))
    ok("F app/, platforms.py, the install helper and READ ME are in it",
       all(f"PeterPiper/{n}" in names for n in
           ("app/PeterPiper.py", "app/peterpiper/platforms.py", "app/install_progress.py",
            "READ ME.txt", "app/requirements.txt")))
    bad = [n for n in names if any(part in ("_out", "_home", "_work", "release", "dev_tests",
                                            "logs", "lab_paths.json", "out")
                                   for part in n.split("/"))]
    ok("F nothing from _out / _home / _work / release / dev_tests / logs / lab_paths.json",
       not bad, str(bad[:5]))
    try:
        bz.check_command([n for n in bz.files_to_ship() if not n.endswith(".command")])
        stopped = False
    except SystemExit:
        stopped = True
    ok("F a missing .command stops the build", stopped)


# ===================================================================== G
def part_g():
    own = ["absorb.py", "updater.py", "safety.py", "syscheck.py", "selftest.py",
           "gui/absorbdlg.py", "gui/syscheckdlg.py", "gui/updatedlg.py"]
    hits = []
    for rel in own:
        text = (REPO / "app" / "peterpiper" / rel).read_text(encoding="utf-8")
        for i, ln in enumerate(text.splitlines(), 1):
            if ln.lstrip().startswith("#"):
                continue
            if re.search(r"sys\.platform\s*[=!]=|os\.name\s*[=!]=|os\.startfile|import winreg|"
                         r"\.windll\.", ln):
                hits.append(f"{rel}:{i}")
    ok("G the launch part's files ask platforms.py, not sys.platform / os.name / winreg / "
       "windll themselves", not hits, str(hits))
    text = (REPO / "app" / "peterpiper" / "platforms.py").read_text(encoding="utf-8")
    ok("G platforms.py uses Python's own library only (the launchers run it before any "
       "package is installed)",
       not re.search(r"^\s*(from|import)\s+(PySide6|numpy|peterpiper|\.)", text, re.M))


# ===================================================================== H
def program4x(folder: Path, ver: str = "4.0") -> Path:
    """A fake PeterPiper 4.x program folder (both launchers, app/, the readme)."""
    for n in (f"PeterPiperV{ver}.bat", f"PeterPiperV{ver}.command", "READ ME.txt",
              "app/peterpiper/__init__.py", "app/requirements.txt"):
        mk(folder / n, "x\n")
    return folder


def _old_install(profile: Path, folder: Path, ver: str) -> Path:
    """~/.PeterPiperV<ver> with a private Python and shortcuts_for.txt naming
    the .command in `folder` (as that version's launcher leaves it)."""
    h = profile / f".PeterPiperV{ver}"
    mk(h / "venv" / "installed_requirements.txt", "x\n")
    mk(h / "shortcuts_for.txt", f"{folder / f'PeterPiperV{ver}.command'}\n")
    return h


def part_h():
    import peterpiper
    # 4.4 one folder: the launchers carry no version (was: PeterPiperV4.3.bat / .command)
    ok("H the version is in APP_NAME / __version__ only; the launchers are PeterPiper.bat / "
       ".command; with a version only 4.3's two stand-ins (they start those)",
       re.fullmatch(r"PeterPiperV\d+\.\d+", peterpiper.APP_NAME) is not None
       and peterpiper.__version__.startswith(peterpiper.APP_NAME[len("PeterPiperV"):] + ".")
       and BAT.name == "PeterPiper.bat" and CMD.name == "PeterPiper.command"
       and sorted(f.name for f in list(REPO.glob("PeterPiperV*.bat"))
                  + list(REPO.glob("PeterPiperV*.command")))
       == ["PeterPiperV4.3.bat", "PeterPiperV4.3.command"])
    cmd = CMD.read_text(encoding="ascii")
    code = "\n".join(ln for ln in cmd.splitlines() if not ln.lstrip().startswith("#"))
    # 4.4 one folder: was "the .command reuses an identical install newest first ..."
    ok("H 4.4: the .command never looks into an older version's install; its name is "
       "PeterPiper and the version it shows is read from the program",
       ".PeterPiperV" not in code and 'PP_NAME="PeterPiper"' in cmd
       and 'PP_TITLE="PeterPiper $PP_VER"' in cmd and "__version__" in code)

    # absorb: a fake Mac where 4.0, 4.1 and then 4.2 were installed; the wrapper app
    # starts 4.2
    base = OUT / "take in 4.2 4.1 4.0"
    profile, data = base / "Users" / "you", base / "data"
    apps1, apps2 = base / "Applications", profile / "Applications"
    mkdirs(profile, data, apps1)
    olds = {v: program4x(base / "Lab's PeterPiper" / f"PeterPiperV{v}", v)
            for v in ("4.0", "4.1", "4.2")}
    mk(olds["4.2"] / "my notes.txt", "keep me\n")
    new = base / "PeterPiperV4.3"
    mk(new / "PeterPiperV4.3.command", "#!/bin/bash\n")
    mk(new / "app" / "peterpiper" / "assets" / "PeterPiper.icns", b"icns")
    homes = {v: _old_install(profile, olds[v], v) for v in olds}
    P.write_mac_app(apps2, olds["4.2"] / "PeterPiperV4.2.command", None, "4.2.0")
    pl = A.Places(profile=profile, program=new, data=data, app_dirs=[apps1, apps2],
                  running=(4, 3), running_bat=new / "PeterPiperV4.3.command")
    found = A.find(pl)
    byv = {f.version: f for f in found}
    fs = {v: byv.get(tuple(int(x) for x in v.split("."))) for v in olds}
    ok("H Mac: 4.3 finds 4.0, 4.1 AND 4.2 - their program folders (from shortcuts_for.txt) "
       "and ~/.PeterPiperV4.x; the launcher-made app is not an old version",
       len(found) == 3 and all(fs[v] is not None and fs[v].programs == [olds[v]]
                               and fs[v].home == homes[v] and not fs[v].apps for v in olds)
       and fs["4.2"].running_label == "PeterPiper 4.3", str(found))
    app = apps2 / "PeterPiper.app"
    moved = []
    outs = {}
    for v in ("4.0", "4.1"):
        outs[v] = A.absorb(fs[v], pl, recycler=lambda i: moved.append(i) or "",
                           checker=lambda i: "") if fs[v] else None
    ok("H ... absorbing 4.0 and 4.1 leaves the app that starts 4.2 (still there) as it is",
       all(o is not None and not o.problem and not o.shortcuts for o in outs.values())
       and P.mac_app_launcher(app) == str(olds["4.2"] / "PeterPiperV4.2.command"),
       str({v: (o.shortcuts if o else None) for v, o in outs.items()}))
    out42 = A.absorb(fs["4.2"], pl, recycler=lambda i: moved.append(i) or "",
                     checker=lambda i: "") if fs["4.2"] else None
    ok("H ... absorbing 4.2 re-points ~/Applications/PeterPiper.app to 4.3's .command "
       "(version 4.3.x, still the launcher's own app)",
       out42 is not None and not out42.problem
       and P.mac_app_launcher(app) == str(new / "PeterPiperV4.3.command")
       and P.mac_app_version(app) == peterpiper.__version__ and P.is_our_mac_app(app)
       and any("now starts PeterPiperV4.3.command" in s for s in out42.shortcuts)
       and (app / "Contents" / "Resources" / "PeterPiper.icns").is_file(),
       str(out42.shortcuts if out42 else None))
    names = [str(i.relative_to(base)).replace("\\", "/") for i in moved]
    want = {f"Lab's PeterPiper/PeterPiperV{v}/{n}" for v in olds
            for n in (f"PeterPiperV{v}.bat", f"PeterPiperV{v}.command", "app", "READ ME.txt")}
    want |= {f"Users/you/.PeterPiperV{v}/venv" for v in olds}
    ok("H ... 4.0's, 4.1's and 4.2's program files and private Pythons go to the (fake) "
       "Trash; the user's file stays",
       want <= set(names) and (olds["4.2"] / "my notes.txt").is_file()
       and not any(i.name == "PeterPiper.app" for i in moved), str(sorted(names)))

    # Macs where the wrapper app still starts 4.0's / 4.1's .command: re-pointed when that
    # version is taken in
    for v in ("4.0", "4.1"):
        base1 = OUT / f"take in {v} (app)"
        prof1, apps4 = base1 / "you", base1 / "you" / "Applications"
        o = program4x(base1 / f"PeterPiperV{v}", v)
        _old_install(prof1, o, v)
        P.write_mac_app(apps4, o / f"PeterPiperV{v}.command", None, f"{v}.1")
        new1 = base1 / "PeterPiperV4.3"
        mk(new1 / "PeterPiperV4.3.command", "#!/bin/bash\n")
        pl1 = A.Places(profile=prof1, program=new1, data=base1 / "data", app_dirs=[apps4],
                       running=(4, 3), running_bat=new1 / "PeterPiperV4.3.command")
        fa = A.find(pl1)
        outa = A.absorb(fa[0], pl1, recycler=lambda i: "", checker=lambda i: "") if fa else None
        ok(f"H Mac: an app that still starts {v}'s .command is re-pointed to 4.3's too",
           len(fa) == 1 and fa[0].version == tuple(int(x) for x in v.split("."))
           and outa is not None and not outa.problem
           and P.mac_app_launcher(apps4 / "PeterPiper.app")
           == str(new1 / "PeterPiperV4.3.command"), str(fa))

    # 4.3 started with 4.2's reused private Python; the wrapper starts something else
    base2 = OUT / "take in 4.2 b"
    prof2, apps3 = base2 / "you", base2 / "you" / "Applications"
    old2 = program4x(base2 / "PeterPiperV4.2", "4.2")
    _old_install(prof2, old2, "4.2")
    other = base2 / "Code" / "PeterPiperV1.2.command"
    P.write_mac_app(apps3, other, None, "1.2.2")
    new2 = base2 / "PeterPiperV4.3"
    mk(new2 / "PeterPiperV4.3.command", "#!/bin/bash\n")
    venv42 = prof2 / ".PeterPiperV4.2" / "venv"
    pl2 = A.Places(profile=prof2, program=new2, data=base2 / "data", app_dirs=[apps3],
                   in_use=[venv42], running=(4, 3), running_bat=new2 / "PeterPiperV4.3.command")
    fb = A.find(pl2)
    ok("H 4.3 started with 4.2's reused private Python: that venv is kept "
       "('kept: PeterPiper 4.3 uses it')",
       len(fb) == 1 and fb[0].version == (4, 2)
       and fb[0].keep_home == "kept: PeterPiper 4.3 uses it", str(fb))
    moved2 = []
    out2 = A.absorb(fb[0], pl2, recycler=lambda i: moved2.append(i) or "",
                    checker=lambda i: "") if fb else None
    ok("H ... the venv is not moved; a wrapper app that starts another version stays as it is",
       out2 is not None and not out2.problem and venv42.is_dir()
       and not any(_same_path(i, venv42) for i in moved2) and not out2.shortcuts
       and P.mac_app_launcher(apps3 / "PeterPiper.app") == str(other), str(moved2))

    # developer copies (git checkouts) of 4.0, 4.1 and 4.2 next to the running 4.3: left alone
    base3 = OUT / "dev copies"
    prof3, code, apps5 = base3 / "you", base3 / "CODE", base3 / "you" / "Applications"
    devs = {}
    for v in ("4.0", "4.1", "4.2"):
        d = program4x(code / f"PeterPiperV{v}", v)
        (d / ".git").mkdir(parents=True, exist_ok=True)
        _old_install(prof3, d, v)
        devs[v] = d
    P.write_mac_app(apps5, devs["4.2"] / "PeterPiperV4.2.command", None, "4.2.0")
    new3 = code / "PeterPiperV4.3"                 # the zip unpacked next to them
    mk(new3 / "PeterPiperV4.3.command", "#!/bin/bash\n")
    pl3 = A.Places(profile=prof3, program=new3, data=base3 / "data", app_dirs=[apps5],
                   running=(4, 3), running_bat=new3 / "PeterPiperV4.3.command")
    fd = A.find(pl3)
    ok("H developer copies (.git) of 4.0, 4.1 and 4.2: found as developer copies only, never "
       "offered as program files; their private Pythons kept",
       len(fd) == 3 and all(not f.programs and len(f.dev_copies) == 1
                            and f.keep_home.startswith("kept: the developer copy")
                            for f in fd), str(fd))
    moved3, outs3 = [], []
    for f in fd:
        outs3.append(A.absorb(f, pl3, recycler=lambda i: moved3.append(i) or "",
                              checker=lambda i: ""))
    ok("H ... absorbing moves nothing of them, and the app that starts the 4.2 developer "
       "copy is not re-pointed",
       not moved3 and all(not o.shortcuts for o in outs3)
       and all((d / "app").is_dir() and (d / ".git").is_dir() for d in devs.values())
       and (prof3 / ".PeterPiperV4.2" / "venv").is_dir()
       and P.mac_app_launcher(apps5 / "PeterPiper.app")
       == str(devs["4.2"] / "PeterPiperV4.2.command"), str(moved3))

    # 4.0.x's, 4.1.x's and 4.2.x's "Check for updates": PeterPiperV4.3.zip is a NEW
    # program folder
    z = OUT / "PeterPiperV4.3.zip"
    with zipfile.ZipFile(z, "w") as zz:
        for n in ("PeterPiperV4.3/PeterPiperV4.3.bat", "PeterPiperV4.3/app/requirements.txt",
                  "PeterPiperV4.3/app/peterpiper/__init__.py"):
            zz.writestr(n, "x\n")
    for v in ("4.0", "4.1", "4.2"):
        inst = program4x(OUT / f"inst{v}" / f"PeterPiperV{v}", v)
        # 4.4 one folder: the updater no longer has an APP_NAME to set (what the REAL
        # 4.3 updater does with a 4.4 zip is checked in test_v44_onefolder.py)
        p = U.plan(z, inst)
        ok(f"H {v}.x updater: PeterPiperV4.3.zip -> a new folder ('its program folder is "
           f"new'), never over {v}", p["mode"] == "new_folder" and p["top"] == "PeterPiperV4.3"
           and p["why"] == "its program folder is new", str(p))
    rel = {"assets": [{"name": "PeterPiper-4.3.0-macOS-Intel.dmg"},
                      {"name": "PeterPiper-4.3.0-macOS-AppleChip.dmg"},
                      {"name": "PeterPiperV4.3.zip"}]}
    ok("H ... a release that still carries .dmg files: the one zip is what is taken",
       U.pick_asset(rel, "zip")["name"] == "PeterPiperV4.3.zip"
       and U.pick_asset(rel)["name"] == "PeterPiperV4.3.zip")


def _same_path(a: Path, b: Path) -> bool:
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def main():
    for part in (part_a, part_b, part_c, part_d, part_e, part_f, part_g, part_h):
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
