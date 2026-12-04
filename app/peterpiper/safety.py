"""Local output safeguards; no network access or analysis calculations."""
from __future__ import annotations

import os
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Optional

# --------------------------------------------------------------------------
#  Long paths (Windows). Without the extended-length form a path longer than
#  260 characters (folders: 248) cannot be opened or created, and results go
#  deep: <your folder>/OUTPUT_<file>/Export_<date>/<Compartment>/Prism graphs/
#  <file>_<compartment>_<quantity>.prism. Every file the app writes or reads
#  back goes through long_path() (the \\?\ form); what the user is SHOWN uses
#  plain_path() / error_text() (the normal form).
# --------------------------------------------------------------------------
#  4.0: long_path() / plain_path() live in platforms.py, the one place for what
#  differs between Windows and macOS (the \\?\ form is Windows only; elsewhere
#  a path is returned unchanged). Their names stay here for every caller.
from .platforms import IS_MAC, IS_WIN, _LONG, _LONG_UNC, long_path, plain_path  # noqa: E402,F401


def error_text(exc: BaseException) -> str:
    """A file error in words with the normal path form (str(OSError) shows the
    path with doubled backslashes and the \\\\?\\ prefix)."""
    if isinstance(exc, OSError) and exc.filename:
        what = exc.strerror or type(exc).__name__
        text = f"{what}: {plain_path(str(exc.filename))}"
        if exc.filename2:
            text += f" -> {plain_path(str(exc.filename2))}"
        return text
    text = str(exc) or type(exc).__name__
    return text.replace(_LONG_UNC, "\\\\").replace(_LONG, "")


def make_dirs(path) -> None:
    """Create a folder (and its parents) - long paths included."""
    os.makedirs(long_path(path), exist_ok=True)


# --------------------------------------------------------------------------
#  Results folders that cannot be written (1.0.3). The usual case: a drive
#  formatted for Windows (NTFS) on a Mac - macOS reads it but cannot write to
#  it, so OUTPUT_<movie> cannot be made next to the movie. The movie itself is
#  only ever read, so it can stay where it is; only the results move.
# --------------------------------------------------------------------------
_EROFS = 30                       # errno: read-only file system
_WRITE_PROTECT = 19               # winerror: the media is write protected


def write_problem(exc: BaseException, path="") -> str:
    """Why a folder cannot be written, in plain words."""
    import errno
    err = getattr(exc, "errno", None)
    if err == _EROFS or getattr(exc, "winerror", None) == _WRITE_PROTECT:
        text = "the drive is read-only"
        if IS_MAC and str(path).startswith("/Volumes/"):
            text += (" on this Mac. Drives formatted for Windows (NTFS) can be read "
                     "by macOS but not written to")
        return text
    if err in (errno.EACCES, errno.EPERM):
        return "you do not have permission to write there"
    if err == errno.ENOSPC:
        return "the drive is full"
    return error_text(exc)


def folder_problem(path) -> Optional[str]:
    """None if results can be written in `path`; else why not, in plain words.
    Creates the folder (as starting an analysis does anyway) and a small test
    file in it, which is removed again."""
    try:
        make_dirs(path)
        fd, probe = tempfile.mkstemp(prefix=".peterpiper_write_test_", dir=long_path(path))
        os.close(fd)
        os.remove(probe)
    except OSError as exc:
        return write_problem(exc, path)
    return None


def looks_read_only(path) -> bool:
    """A quick check that writes nothing: the nearest existing folder above
    `path` is on a drive mounted read-only (macOS, Linux). Always False on
    Windows, where folder_problem() is the real test."""
    if IS_WIN or not path:
        return False
    p = Path(os.path.abspath(os.fspath(path)))
    while not p.exists() and p != p.parent:
        p = p.parent
    try:
        return bool(os.statvfs(p).f_flag & os.ST_RDONLY)
    except (OSError, AttributeError):
        return False


def exists(path) -> bool:
    return bool(path) and os.path.exists(long_path(path))


def is_dir(path) -> bool:
    return bool(path) and os.path.isdir(long_path(path))


_NOT_IN_NAMES = '<>:"/\\|?*'


def plain_name(text) -> str:
    """4.3: text for use inside a file name: the characters Windows does not allow
    become '_'. macOS allows them, so a movie renamed on a Mac may hold : ? * " |
    < > (a "/" typed in Finder is kept as ":") - and every file named after it
    was refused. A name Windows allows comes back unchanged."""
    return "".join("_" if (ord(ch) < 32 or ch in _NOT_IN_NAMES) else ch for ch in str(text))


def movie_stem(nd2_path) -> str:
    """The movie's name without '.nd2', safe inside a file name (plain_name)."""
    return plain_name(Path(str(nd2_path)).stem)


def validate_filename_part(value: str, label: str = "Name") -> str:
    """Reject Windows/path syntax rather than silently changing user labels."""
    if (not value or value in (".", "..") or value.endswith((" ", "."))
            or any(ord(ch) < 32 or ch in _NOT_IN_NAMES for ch in value)):
        raise ValueError(
            f"{label} must be a plain name without path separators, control "
            'characters, <>:"|?*, or a trailing space/period.')
    reserved = {"CON", "PRN", "AUX", "NUL"}
    reserved.update(f"{prefix}{n}" for prefix in ("COM", "LPT") for n in range(1, 10))
    if value.split(".", 1)[0].upper() in reserved:
        raise ValueError(f"{label} is a reserved Windows filename.")
    return value


@contextmanager
def new_output_file(path: Path):
    """Exclusively create an output, adding _2, _3, ... instead of overwriting.

    The exclusive open also refuses an existing symlink at the output filename.
    A failed write can leave a partial new file, but never replaces an old file.
    Works past Windows' 260-character limit (the path yielded is in the form
    given: show it with plain_path).
    """
    path = Path(path)
    validate_filename_part(path.name, "Output filename")
    make_dirs(path.parent)
    number = 1
    while True:
        candidate = (path if number == 1 else
                     path.with_name(f"{path.stem}_{number}{path.suffix}"))
        try:
            stream = open(long_path(candidate), "xb")
        except FileExistsError:
            number += 1
            continue
        with stream:
            yield candidate, stream
        return


@contextmanager
def replace_own_file(path: Path):
    """v2.3: write one of the app's OWN files (the current session file, the
    run index) so that it is either fully the old or fully the new version.

    The bytes go to a temporary file in the same folder, are flushed to disk,
    and then take the old file's place in one step (os.replace). A crash, a
    full disk or an error while writing leaves the old file untouched (the
    temporary file is removed). Results the user keeps (workbooks, PNGs, Prism,
    exported ROI files) never use this - they use new_output_file above.
    """
    path = Path(path)
    validate_filename_part(path.name, "Output filename")
    make_dirs(path.parent)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.stem[:24]}.", suffix=".tmp",
                               dir=long_path(path.parent))
    try:
        with os.fdopen(fd, "wb") as stream:
            yield stream
            stream.flush()
            os.fsync(stream.fileno())
        _replace(tmp, long_path(path))
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _replace(src: str, dst: Path, tries: int = 8) -> None:
    """os.replace, retried briefly: on Windows a virus scanner or the file
    indexer can hold the old file open for a moment."""
    for i in range(tries):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(0.05 * (i + 1))
