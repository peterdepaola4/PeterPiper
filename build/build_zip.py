"""
Developer tool (not shipped): build the PeterPiper zip that is sent to lab mates.

    python build/build_zip.py [--out DIR] [--force] [--unzip DIR]

4.4: ONE program folder for every version. The zip is <out>/PeterPiperV<x.y>.zip
(x.y from __version__ in app/peterpiper/__init__.py, e.g. PeterPiperV4.4.zip - the
release file keeps the version in its NAME, because installed PeterPiper 4.0 - 4.3
look for exactly that name when they check for updates), and every file in it is
under the top folder "PeterPiper/" - no version: PeterPiper updates itself in that
folder (app/peterpiper/updater.py).

Only files tracked by git ship: a stray untracked file or folder (test output, a
release folder ...) is skipped and listed, never shipped. Also left out: .git,
dev_tests, build, _home, out, _out, _work, release, __pycache__ folders, *.pyc
files and git's own files (.gitignore, .gitattributes). The zip is reproducible:
files in sorted order, one fixed timestamp (the time of the current git commit),
unix permission bits 0644 (0755 for *.command / *.sh launchers, 0755 for folders).

One file is made here and is not in git: app/RELEASE_FILES.txt, the list of this
release's files (one relative path per line, itself included). The updater of an
installed PeterPiper compares its own list with the new release's and removes the
program files the new release no longer has - only those, never anything else.

ONE zip for Windows AND macOS. It must hold both launchers: PeterPiper.bat
(Windows line endings, CRLF) and PeterPiper.command (Unix line endings, LF, and
the executable bit 0755 in the zip entry, which macOS' Archive Utility restores
when the zip is double-clicked) - the build stops if either is missing or has
the wrong line endings. Never shipped either: lab_paths.json, logs folders.

--unzip DIR extracts the zip into DIR/PeterPiper/ (refuses if that folder
already exists) and checks that every extracted file is byte-identical to the
repository file and that nothing is missing or extra.

Never overwrites: an existing zip is only replaced with --force.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", "dev_tests", "build", "_home", "out", "_out", "_work", "release",
             "__pycache__", "logs",
             "addons"}        # 4.5: addons are on GitHub only - a person adds one by hand
SKIP_FILES = {".gitignore", ".gitattributes", "lab_paths.json"}
SKIP_SUFFIXES = {".pyc", ".pyo"}
EXEC_SUFFIXES = {".command", ".sh"}
FOLDER = "PeterPiper"                     # 4.4: the top folder in the zip - no version
MANIFEST = "app/RELEASE_FILES.txt"        # 4.4: the list of this release's files
# 4.4: the picture guide (PDF) and its movie (MP4) ship - "First look" in the program
# opens them; the same movie as a GIF (5 MB, for the project's web page) does not ship
GUIDE_DIR = "docs/guide/"
GUIDE_SKIP = {".gif"}


def app_name() -> str:
    """4.4: the top folder in the zip and the launchers' name: "PeterPiper"."""
    return FOLDER


def version() -> str:
    text = (REPO / "app" / "peterpiper" / "__init__.py").read_text(encoding="utf-8")
    m = re.search(r'^__version__\s*=\s*"([^"]+)"', text, re.M)
    if not m:
        raise SystemExit("__version__ not found in app/peterpiper/__init__.py")
    return m.group(1)


def zip_name() -> str:
    """The release file: PeterPiperV<x.y>.zip (what PeterPiper 4.0 - 4.3 look for)."""
    nums = re.findall(r"\d+", version())
    if len(nums) < 2:
        raise SystemExit(f"cannot read a version x.y from {version()!r}")
    return f"PeterPiperV{nums[0]}.{nums[1]}.zip"


def manifest_bytes(files: list) -> bytes:
    """app/RELEASE_FILES.txt: every file of this release (itself too), one
    relative path per line, sorted."""
    lines = [f"# PeterPiper {version()} - the files of this release (made by build/build_zip.py).",
             "# An update removes program files that are in the old list and not in the new one.",
             "# Do not edit."] + sorted(set(files) | {MANIFEST})
    return ("\n".join(lines) + "\n").encode("utf-8")


def git_tracked():
    """Repository-relative paths git tracks (None if git cannot be asked)."""
    try:
        out = subprocess.run(["git", "-C", str(REPO), "ls-files", "-z"], capture_output=True,
                             check=True).stdout.decode("utf-8")
    except Exception:                                  # noqa: BLE001
        return None
    return {p for p in out.split("\0") if p}


def files_to_ship(report: bool = False) -> list:
    """Repository-relative POSIX paths of the shipped files, sorted: the files on
    disk that git tracks (untracked strays are skipped; listed when report)."""
    tracked = git_tracked()
    out = []
    for root, dirs, files in os.walk(REPO):
        rel_root = Path(root).relative_to(REPO)
        # skip folders by name at any depth (dev_tests etc. only exist at the top)
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for f in files:
            if f in SKIP_FILES or Path(f).suffix.lower() in SKIP_SUFFIXES:
                continue
            rel = (rel_root / f).as_posix()
            if rel == MANIFEST:                        # made by the build, never taken from disk
                continue
            if rel.startswith(GUIDE_DIR) and Path(f).suffix.lower() in GUIDE_SKIP:
                continue                               # the guide's GIF: for the web page only
            if tracked is not None and rel not in tracked:
                if report:
                    print(f"skipped (not in git): {rel}")
                continue
            out.append(rel)
    return sorted(out)


def zip_time() -> tuple:
    """The current git commit's time (local), else 1980-01-01: one fixed stamp."""
    try:
        iso = subprocess.run(["git", "-C", str(REPO), "log", "-1", "--format=%cI"],
                             capture_output=True, text=True, check=True).stdout.strip()
        t = _dt.datetime.fromisoformat(iso)
        return (t.year, t.month, t.day, t.hour, t.minute, t.second - t.second % 2)
    except Exception:
        return (1980, 1, 1, 0, 0, 0)


def _info(name: str, mode: int, when: tuple) -> zipfile.ZipInfo:
    zi = zipfile.ZipInfo(name, date_time=when)
    zi.create_system = 3                      # unix, so the permission bits are honoured
    zi.external_attr = (mode & 0xFFFF) << 16
    if name.endswith("/"):
        zi.external_attr |= 0x10              # MS-DOS directory flag
    else:
        zi.compress_type = zipfile.ZIP_DEFLATED
    return zi


def check_command(files: list) -> None:
    """4.0: the Mac launcher is there, starts with #!/bin/bash and has LF line
    endings only (bash cannot run a file with CR characters)."""
    name = app_name()
    if f"{name}.command" not in files:
        raise SystemExit(f"{name}.command (the Mac launcher) not found in the repository root "
                         "(or not in git)")
    data = (REPO / f"{name}.command").read_bytes()
    if b"\r" in data:
        raise SystemExit(f"{name}.command must have Unix (LF) line endings only - see "
                         ".gitattributes (*.command text eol=lf)")
    if not data.startswith(b"#!/bin/bash\n"):
        raise SystemExit(f"{name}.command must start with #!/bin/bash")


def build(out_dir: Path, force: bool) -> Path:
    name = app_name()
    files = files_to_ship(report=True)
    bat = REPO / f"{name}.bat"
    if f"{name}.bat" not in files:
        raise SystemExit(f"{name}.bat not found in the repository root")
    data = bat.read_bytes()
    if data.count(b"\r\n") != data.count(b"\n"):
        raise SystemExit(f"{name}.bat must have Windows (CRLF) line endings only")
    check_command(files)
    if git_tracked() is None:
        print("WARNING  git not available: every file on disk ships (check for strays)")
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / zip_name()
    manifest = manifest_bytes(files)
    if target.exists() and not force:
        raise SystemExit(f"{target} already exists (use --force to replace it)")
    when = zip_time()
    tmp = target.with_name(target.name + ".part")
    dirs = sorted({p.rsplit("/", i)[0] for p in files for i in range(1, p.count("/") + 1)})
    with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        z.writestr(_info(f"{name}/", 0o40755, when), b"")
        for d in dirs:
            z.writestr(_info(f"{name}/{d}/", 0o40755, when), b"")
        for rel in sorted(files + [MANIFEST]):
            mode = 0o100755 if Path(rel).suffix in EXEC_SUFFIXES else 0o100644
            data = manifest if rel == MANIFEST else (REPO / rel).read_bytes()
            z.writestr(_info(f"{name}/{rel}", mode, when), data)
    os.replace(tmp, target)
    total = 0
    with zipfile.ZipFile(target) as z:
        for zi in z.infolist():
            if zi.is_dir():
                continue
            total += zi.file_size
            print(f"  {oct(zi.external_attr >> 16 & 0o777)[2:]:>4s} {zi.file_size:>10,d}  {zi.filename}")
    print(f"{len(files) + 1} files (with {MANIFEST}), {total:,d} bytes unpacked; "
          f"{target} = {target.stat().st_size:,d} bytes")
    return target


def unzip_and_verify(zip_path: Path, dest: Path) -> bool:
    name = app_name()
    top = dest / name
    if top.exists():
        raise SystemExit(f"{top} already exists - remove it first (nothing was changed)")
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        for n in z.namelist():                # no absolute paths / '..' in our own zip
            if not n.startswith(f"{name}/") or ".." in n.split("/"):
                raise SystemExit(f"unexpected entry {n!r}")
        z.extractall(dest)
    shipped = files_to_ship()
    manifest = manifest_bytes(shipped)
    want = sorted(shipped + [MANIFEST])
    got = sorted(p.relative_to(top).as_posix() for p in top.rglob("*") if p.is_file())
    ok = True
    for rel in sorted(set(want) | set(got)):
        if rel not in got:
            ok = False
            print(f"MISSING  {rel}")
        elif rel not in want:
            ok = False
            print(f"EXTRA    {rel}")
        elif (top / rel).read_bytes() != (manifest if rel == MANIFEST
                                          else (REPO / rel).read_bytes()):
            ok = False
            print(f"DIFFERS  {rel}")
    print(("OK" if ok else "FAILED") +
          f": {len(got)} files in {top} " +
          ("are byte-identical to the repository" if ok else "do not match the repository"))
    return ok


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", default=str(REPO / "out"), help="folder for the zip")
    ap.add_argument("--force", action="store_true", help="replace an existing zip")
    ap.add_argument("--unzip", metavar="DIR", help="also extract it into DIR and verify")
    a = ap.parse_args()
    target = build(Path(a.out), a.force)
    if a.unzip:
        return 0 if unzip_and_verify(target, Path(a.unzip)) else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
