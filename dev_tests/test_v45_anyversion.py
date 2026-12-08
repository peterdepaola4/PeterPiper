"""
Developer test (not shipped): PeterPiper 4.5.1 - ANY older version comes to the newest.

    python dev_tests/test_v45_anyversion.py

Every released PeterPiper is in this repository as a git tag (v1.0.1 ...). This test
takes each one's files from its tag and runs that version's OWN code - in a separate
Python, so none of it is mixed with this version - against the zip built from this
repository. No network, no real shortcut, nothing is installed, no window is opened;
everything is written under <repo>/_out/v45_anyversion. A version whose tag is not in
this copy of the repository is skipped, and that is said.

A) the zip: ONE start file per system (PeterPiper.bat, PeterPiper.command) and nothing
   named after an older version; the quick start says so.
B) every released version with "Check for updates" (1.1.0, 1.2.0, 1.2.1, 1.2.2, 4.0.0,
   4.0.1, 4.2.0, 4.3.0), its own updater: it takes the release file by its name, sees
   this version as newer, plans a NEW folder and unpacks "PeterPiper" next to its own
   folder - every file of the release, its own folder unchanged. Its message then
   says "the .bat in that folder" (1.x: there is exactly one) or names a file with its
   own number (4.0 - 4.3: not there) - and it opens the folder, which shows the one
   start file.
C) 4.4.0 and 4.5.0, their own updater: an update IN PLACE, and the package lists are
   the same (no packages are fetched).
D) a made-up computer with every older version on it (1.0, 1.1, 1.2, 4.0, 4.2, 4.3 -
   the program folder as its zip had it, and its own install folder, for 4.x with the
   uv / python folders of an install made without Python): this version, never started
   before, finds each one and takes each one in; nothing of PeterPiper's is left in
   those folders, what is the person's own stays, the new folder is untouched; the
   Python the running program itself was made from is never moved. (The "Recycle
   Bin" is a folder under _out.)
E) the other way round, with each old version's own code (1.2.2, 4.0.1, 4.2.0, 4.3.0):
   started while a never-started new folder is next to it - also one renamed
   "PeterPiperV<x.y>" - it does not take that folder for an older version. And why no
   file named after an older version is ever added to the zip: with one in it, 4.3's
   own code does take the folder for an older version.
Exit code 0 = every check passed.
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:                                                  # noqa: BLE001
    pass
HERE = Path(__file__).resolve().parent
REPO = HERE.parent
OUT = REPO / "_out" / "v45_anyversion"
shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir(parents=True)
os.environ["PETERPIPER_HOME"] = str(OUT / "home")
sys.path.insert(0, str(REPO / "app"))

import peterpiper                                                  # noqa: E402
from peterpiper import absorb as A                                 # noqa: E402
from peterpiper import updater as U                                # noqa: E402

N = [0]
FAILS = []
WIN = sys.platform == "win32"
MAC = sys.platform == "darwin"
XY = ".".join(peterpiper.__version__.split(".")[:2])
BUILT = {}

# every release, by its tag: (tag, the x.y in its names)
UPDATERS = (("v1.1.0", "1.1"), ("v1.2.0", "1.2"), ("v1.2.1", "1.2"), ("v1.2.2", "1.2"),
            ("v4.0.0", "4.0"), ("v4.0.1", "4.0"), ("v4.2.0", "4.2"), ("v4.3.0", "4.3"))
IN_PLACE = ("v4.4.0", "v4.5.0")
ON_THE_PC = (("v1.0.3", "1.0"), ("v1.1.0", "1.1"), ("v1.2.2", "1.2"), ("v4.0.1", "4.0"),
             ("v4.2.0", "4.2"), ("v4.3.0", "4.3"))
RUNNERS = (("v1.2.2", "1.2"), ("v4.0.1", "4.0"), ("v4.2.0", "4.2"), ("v4.3.0", "4.3"))
# what a release zip never had (build/build_zip.py of every version)
NOT_IN_A_ZIP = ("dev_tests", "build", "_work", "addons", ".gitignore", ".gitattributes")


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


def git(*args) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, timeout=300)


def have(tag: str) -> bool:
    try:
        return git("rev-parse", "-q", "--verify", f"refs/tags/{tag}^{{commit}}").returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def tree(tag: str, folder: Path) -> Path:
    """The files of a release as its zip had them, in `folder`."""
    data = git("archive", "--format=zip", tag).stdout
    folder.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        z.extractall(folder)
    for n in NOT_IN_A_ZIP:
        p = folder / n
        if p.is_dir():
            shutil.rmtree(p, ignore_errors=True)
        elif p.exists():
            p.unlink()
    return folder


def old_python(code: str, *args, name: str = "old") -> dict:
    """Run `code` in a separate Python (an older version's own files are imported
    there); what it prints after RESULT comes back."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("PETERPIPER_")}
    env.update({"PETERPIPER_HOME": str(OUT / f"home_{name}"), "PETERPIPER_NO_ABSORB": "1",
                "PETERPIPER_NO_SHORTCUTS": "1", "PYTHONDONTWRITEBYTECODE": "1",
                "PYTHONIOENCODING": "utf-8"})
    try:
        r = subprocess.run([sys.executable, "-B", "-c", code, *[str(a) for a in args]],
                           capture_output=True, text=True, env=env, timeout=600)
    except subprocess.SubprocessError as exc:
        return {"error": repr(exc)}
    line = next((ln for ln in r.stdout.splitlines() if ln.startswith("RESULT ")), "")
    if not line:
        return {"error": (r.stdout + r.stderr)[-600:]}
    return json.loads(line[7:])


def listing(folder: Path) -> list:
    return sorted((p.relative_to(folder).as_posix(), p.stat().st_size)
                  for p in folder.rglob("*") if p.is_file())


def start_files(folder: Path) -> list:
    return sorted(p.name for p in folder.iterdir()
                  if p.is_file() and p.suffix.lower() in (".bat", ".command", ".sh"))


# ===================================================================== A
def part_a():
    spec = importlib.util.spec_from_file_location("build_zip", REPO / "build" / "build_zip.py")
    bz = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bz)
    with contextlib.redirect_stdout(io.StringIO()):
        z = bz.build(OUT / "zip", force=True)
    BUILT["zip"] = z
    with zipfile.ZipFile(z) as zz:
        files = [n for n in zz.namelist() if not n.endswith("/")]
        BUILT["files"] = sorted(n[len("PeterPiper/"):] for n in files)
        BUILT["top"] = sorted(n.split("/")[1] for n in files if n.count("/") == 1)
        for q in ("app/requirements.txt", "app/requirements-compatible.txt"):
            BUILT[q] = zz.read("PeterPiper/" + q).replace(b"\r\n", b"\n")
    starts = sorted(n for n in files if n.lower().endswith((".bat", ".command", ".sh")))
    ok(f"A the zip {z.name}: ONE start file per system (PeterPiper.bat, PeterPiper.command), "
       "no other .bat / .command / .sh anywhere in it - nothing named after an older version",
       starts == ["PeterPiper/PeterPiper.bat", "PeterPiper/PeterPiper.command"], str(starts))
    q = (REPO / "READ ME.txt").read_text(encoding="utf-8")
    flat = " ".join(q.split())
    ok("A the quick start says it: coming from an older version, double-click PeterPiper.bat / "
       "PeterPiper.command - the one start file; a file with the old number is not there",
       "COMING FROM 4.3 OR OLDER (1.1, 1.2, 4.0, 4.2, 4.3)" in flat
       and "the one start file, whichever version you come from" in flat
       and "there is no such file" in flat)


# ===================================================================== B
STEP_B = r'''
import json, sys
from pathlib import Path
folder, zp, new_version = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
sys.path.insert(0, str(folder / "app"))
import peterpiper
from peterpiper import updater as U
out = {"version": peterpiper.__version__, "app_name": peterpiper.APP_NAME,
       "kind": U.kind_of_install(folder)}
rel = {"assets": [{"name": "Source code.zip"}, {"name": zp.name}]}
try:
    a = U.pick_asset(rel, "zip")
except TypeError:
    a = U.pick_asset(rel)
out["asset"] = (a or {}).get("name")
out["newer"] = bool(U.is_newer(new_version))
p = U.plan(zp, folder)
out["mode"], out["why"], out["packages"] = p["mode"], p.get("why", ""), p.get("packages")
out["dest"] = str(U.unpack_new_folder(zp, folder)) if p["mode"] == "new_folder" else ""
out["named"] = U.launcher_name() if hasattr(U, "launcher_name") else ""
dlg = (folder / "app" / "peterpiper" / "gui" / "updatedlg.py").read_text(encoding="utf-8")
out["says_the_bat"] = "Start it with the .bat in that folder" in dlg
out["says_named"] = "Start it with {U.launcher_name()} in that folder" in dlg
out["opens"] = "W.open_path(str(dest))" in dlg
print("RESULT " + json.dumps(out))
'''


def part_b():
    z = BUILT.get("zip")
    if z is None:
        print("SKIP B (no zip was built in part A)")
        return
    for tag, v in UPDATERS:
        if not have(tag):
            print(f"SKIP B {tag} (this copy of the repository does not have that tag)")
            continue
        folder = tree(tag, OUT / "b" / tag / f"PeterPiperV{v}")
        before = listing(folder)
        o = old_python(STEP_B, folder, z, peterpiper.__version__, name=f"b_{tag}")
        if o.get("error"):
            ok(f"B {tag}: its own updater ran", False, o["error"])
            continue
        ok(f"B {tag}: this is that version's own code ({o['version']}, a zip install); it takes "
           f"{z.name} and sees {peterpiper.__version__} as newer",
           "v" + o["version"] == tag and o["app_name"] == f"PeterPiperV{v}" and o["kind"] == "zip"
           and o["asset"] == z.name and o["newer"] is True, str(o)[:200])
        dest = Path(o["dest"]) if o["dest"] else None
        ok(f"B {tag}: it plans a NEW folder and unpacks 'PeterPiper' next to its own",
           o["mode"] == "new_folder" and dest is not None and dest == folder.parent / "PeterPiper"
           and dest.is_dir(), f"{o['mode']}: {o['why']}")
        if dest is None or not dest.is_dir():
            continue
        got = sorted(p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file())
        good = got == BUILT["files"] and listing(folder) == before
        # the Mac start file must stay runnable where the old version ran from a zip on a
        # Mac at all: 4.0 and newer. (1.x from a zip was Windows only - on a Mac it was the
        # app from a .dmg, which never unpacks this zip - and its unpacking drops the bit.)
        runnable = not WIN and v.startswith("4.")
        if good and runnable:
            good = os.access(dest / "PeterPiper.command", os.X_OK)
        ok(f"B {tag}: every file of the release is there" + (" (the .command executable)"
           if runnable else "") + "; its own folder is unchanged", good, f"{len(got)} files")
        starts = start_files(dest)
        if o["says_the_bat"]:
            ok(f"B {tag}: its message says 'Start it with the .bat in that folder' and it opens "
               "the folder - there is exactly ONE .bat, PeterPiper.bat",
               o["opens"] and [n for n in starts if n.endswith(".bat")] == ["PeterPiper.bat"]
               and starts == sorted(U.LAUNCHERS), str(starts))
        else:
            named = o["named"]
            ok(f"B {tag}: its message names '{named}' (it cannot be changed any more) and it "
               "opens the folder - no such file is there; the folder shows the ONE start file "
               "per system, PeterPiper.bat / PeterPiper.command",
               o["says_named"] and o["opens"] and named.startswith(f"PeterPiperV{v}.")
               and not (dest / named).exists() and starts == sorted(U.LAUNCHERS), str(starts))


# ===================================================================== C
def part_c():
    z = BUILT.get("zip")
    if z is None:
        print("SKIP C (no zip was built in part A)")
        return
    for tag in IN_PLACE:
        if not have(tag):
            print(f"SKIP C {tag} (this copy of the repository does not have that tag)")
            continue
        folder = tree(tag, OUT / "c" / tag / "PeterPiper")
        o = old_python(STEP_B, folder, z, peterpiper.__version__, name=f"c_{tag}")
        if o.get("error"):
            ok(f"C {tag}: its own updater ran", False, o["error"])
            continue
        newer = tuple(int(x) for x in peterpiper.__version__.split(".")) > \
            tuple(int(x) for x in o["version"].split("."))
        ok(f"C {tag}: its own updater takes {z.name} and plans an update IN PLACE (its own "
           "folder 'PeterPiper')",
           "v" + o["version"] == tag and o["asset"] == z.name and o["newer"] is newer
           and o["mode"] == "in_place" and not o["dest"], str(o)[:200])
        same = True
        for q in ("app/requirements.txt", "app/requirements-compatible.txt"):
            then = git("show", f"{tag}:{q}").stdout.replace(b"\r\n", b"\n")
            same = same and then == BUILT[q]
        ok(f"C {tag}: the package lists are the same as that release's - the update fetches no "
           "packages", same)


# ===================================================================== D
def part_d():
    z = BUILT.get("zip")
    if z is None:
        print("SKIP D (no zip was built in part A)")
        return
    pc = OUT / "d"
    profile, progs, data, desk, bin_ = (pc / "you", pc / "Programs", pc / "data", pc / "Desktop",
                                        pc / "bin")
    for d in (profile, progs, data, desk, bin_):
        d.mkdir(parents=True)
    there = []
    for tag, v in ON_THE_PC:
        if not have(tag):
            print(f"SKIP D {v} (this copy of the repository does not have the tag {tag})")
            continue
        there.append(v)
        f = tree(tag, progs / f"PeterPiperV{v}")
        mk(f / "my notes.txt", "mine\n")
        mk(f / "results" / "table.csv", "1,2\n")
        h = profile / f".PeterPiperV{v}"
        mk(h / "venv" / "Scripts" / "python.exe")
        mk(h / "shortcuts_for.txt", str(f / f"PeterPiperV{v}.bat") + "\n")
        mk(h / "error_1.txt", "an old error\n")
        if v.startswith("4."):                 # an install made without Python (uv)
            mk(h / "uv" / "uv.exe")
            mk(h / "uv" / "cache" / "wheels" / "a.whl")
            mk(h / "python" / "cpython-3.12" / "python.exe")
        if v == "1.1":
            mk(h / "a file of mine.txt", "mine\n")
    if not there:
        print("SKIP D (no older version's tag is in this copy of the repository)")
        return
    with zipfile.ZipFile(z) as zz:
        zz.extractall(progs)
    new = progs / "PeterPiper"
    new_before = listing(new)
    ok("D default places: the Python this program was made from counts as in use",
       Path(sys.base_prefix) in A.default_places().in_use)
    # the Python the running program was made from lies in an older version's folder
    v_uv = next((v for v in there if v.startswith("4.")), None)
    if v_uv:
        h = profile / f".PeterPiperV{v_uv}"
        pl0 = A.Places(profile=profile, program=new, data=data, shortcut_dirs=[desk],
                       in_use=[h / "python" / "cpython-3.12"], running=A._version_tuple(XY),
                       running_bat=new / "PeterPiper.bat")
        f0 = next((f for f in A.find(pl0) if f.name == f"PeterPiperV{v_uv}"), None)
        ok(f"D the Python the running program was made from, if it lies in {h.name}: that "
           "folder is kept whole",
           f0 is not None and bool(f0.keep_home)
           and not [i for i in A.plan(f0).remove if A._inside(i, h)], str(f0 and f0.keep_home))
    pl = A.Places(profile=profile, program=new, data=data, shortcut_dirs=[desk], in_use=[],
                  running=A._version_tuple(XY), running_bat=new / "PeterPiper.bat")
    found = A.find(pl)
    ok(f"D this version ({peterpiper.__version__}, never started) finds every older version on "
       "the computer and offers each one", sorted("%d.%d" % f.version for f in found)
       == sorted(there) == sorted("%d.%d" % f.version for f in A.to_offer(pl)),
       str(["%d.%d" % f.version for f in found]))
    moved = []

    def recycler(item):
        moved.append(Path(item))
        shutil.move(str(item), str(bin_ / f"{len(moved):04d}_{Path(item).name}"))
        return ""
    for f in found:
        v = "%d.%d" % f.version
        folder, h = progs / f.name, profile / f".{f.name}"
        o = A.absorb(f, pl, recycler=recycler, writer=lambda *a: True)
        left = sorted(p.name for p in folder.iterdir()) if folder.is_dir() else []
        ok(f"D {v}: taken in without a problem; in its program folder only the person's own "
           "files are left (no .github, no launcher, no app)",
           not o.problem and left == ["my notes.txt", "results"]
           and (folder / "results" / "table.csv").is_file(), o.problem or str(left))
        hleft = sorted(p.name for p in h.iterdir()) if h.is_dir() else []
        want = ["a file of mine.txt"] if v == "1.1" else []
        ok(f"D {v}: its own install folder: the packages" + (", uv and python" if v[0] == "4"
           else "") + " are moved" + (" - the person's file stays" if want else
                                      " and the emptied folder is gone"),
           hleft == want and (h.is_dir() if want else not h.exists()), str(hleft))
    ok("D the new folder itself is untouched", listing(new) == new_before)
    again = A.find(pl)
    ok("D at the next start nothing is offered again - also not the version whose install "
       "folder still holds a file of the person's own (it is found, there is nothing to move)",
       A.to_offer(pl) == [] and ["%d.%d" % f.version for f in again] == ["1.1"]
       and not A.has_work(again[0], pl), str(["%d.%d" % f.version for f in again]))
    ok("D nothing outside the older versions' own folders was moved",
       all(any(A._inside(i, o) for o in (progs, profile)) and not A._inside(i, new)
           for i in moved) and len(moved) > 0, f"{len(moved)} items")


# ===================================================================== E
STEP_E = r'''
import dataclasses, json, sys
from pathlib import Path
code = Path(sys.argv[1])
cases = json.loads(sys.argv[2])
sys.path.insert(0, str(code / "app"))
import peterpiper
from peterpiper import absorb as A
run = A._version_tuple(peterpiper.__version__)
names = {f.name for f in dataclasses.fields(A.Places)}
out = {"running": list(run), "cases": {}}
for key, c in cases.items():
    kw = dict(profile=Path(c["profile"]), program=Path(c["own"]), data=Path(c["data"]),
              shortcut_dirs=[], app_dirs=[], in_use=[], running=run, running_bat=None,
              user_home=None)
    pl = A.Places(**{k: v for k, v in kw.items() if k in names})
    target = Path(c["target"])
    reads = A._program_version(target)
    taken = [list(f.version) for f in A.find(pl) if any(str(p) == str(target) for p in f.programs)]
    out["cases"][key] = {"reads": reads, "taken": taken}
print("RESULT " + json.dumps(out))
'''


def part_e():
    files = BUILT.get("top")                    # the files at the top of the new folder
    if files is None:
        print("SKIP E (no zip was built in part A)")
        return
    for tag, v in RUNNERS:
        if not have(tag):
            print(f"SKIP E {tag} (this copy of the repository does not have that tag)")
            continue
        code = OUT / "b" / tag / f"PeterPiperV{v}"
        if not code.is_dir():
            code = tree(tag, OUT / "e_code" / tag / f"PeterPiperV{v}")
        cases = {}
        for key, new_name, extra in (("plain", "PeterPiper", ()),
                                     ("renamed", f"PeterPiperV{XY}", ()),
                                     ("old_name", f"PeterPiperV{XY}", ("PeterPiperV4.0.bat",))):
            base = OUT / "e" / v / key
            own = base / f"PeterPiperV{v}"              # the old version's own folder
            mk(own / "app" / "peterpiper" / "__init__.py")
            mk(own / f"PeterPiperV{v}.bat")
            t = base / new_name                         # the new folder, never started
            mk(t / "app" / "peterpiper" / "__init__.py")
            for n in list(files) + list(extra):
                mk(t / n)
            (base / "you").mkdir()
            (base / "data").mkdir()
            cases[key] = {"own": str(own), "target": str(t), "profile": str(base / "you"),
                          "data": str(base / "data")}
        o = old_python(STEP_E, code, json.dumps(cases), name=f"e_{tag}")
        if o.get("error"):
            ok(f"E {tag}: its own code ran", False, o["error"])
            continue
        c = o["cases"]
        ok(f"E {v} is started next to a never-started new folder 'PeterPiper': its own code does "
           "not see an older version in it", c["plain"] == {"reads": None, "taken": []},
           str(c["plain"]))
        ok(f"E ... the same when that folder was renamed 'PeterPiperV{XY}'",
           c["renamed"] == {"reads": None, "taken": []}, str(c["renamed"]))
        if v in ("4.2", "4.3"):
            ok(f"E (why the zip never gets a file named after an older version) with a "
               f"PeterPiperV4.0.bat in that renamed folder, {v}'s own code takes it for an "
               "older 4.0 and would offer to clear it out",
               c["old_name"]["reads"] == [4, 0] and c["old_name"]["taken"] == [[4, 0]],
               str(c["old_name"]))


def main():
    try:
        has_git = git("rev-parse", "--git-dir").returncode == 0
    except (OSError, subprocess.SubprocessError):
        has_git = False
    if not has_git:
        print("SKIP (this is not a git copy of PeterPiper: the older versions are read from "
              "its tags)")
        print("\n0 / 0 checks passed")
        return 0
    for part in (part_a, part_b, part_c, part_d, part_e):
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
