"""
PeterPiper 4.4 - "First look": the picture guide (PDF) and the 1-minute movie can be
opened from the program (firstlook.py), and they ship in the zip.

A) the two files are found in docs/guide; a folder without them gives no entries;
   an unknown kind gives nothing; opening hands the right file to the computer
B) the start window's More menu holds the two entries (and its other entries are as
   before); with no guide files the menu simply has none
C) the zip ships the PDF and the MP4, not the GIF
"""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "_out" / "v44_firstlook"
shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir(parents=True)
os.environ["PETERPIPER_HOME"] = str(OUT / "home")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["PETERPIPER_NO_UPDATE_CHECK"] = "1"
sys.path.insert(0, str(REPO / "app"))
sys.path.insert(0, str(REPO / "build"))

from PySide6.QtWidgets import QApplication        # noqa: E402

from peterpiper import firstlook as FL            # noqa: E402
from peterpiper import platforms, users           # noqa: E402

N, FAILS = [0], []


def ok(name, cond, info=""):
    N[0] += 1
    print(("PASS " if cond else "FAIL ") + name + (f"  [{info}]" if info else ""), flush=True)
    if not cond:
        FAILS.append(name)


def part_a():
    kinds = [k for k, _t, _h in FL.entries()]
    ok("A the picture guide and the movie are in docs/guide", kinds == ["pdf", "movie"],
       str(kinds))
    ok("A their files: a PDF and an MP4",
       FL.path("pdf").suffix == ".pdf" and FL.path("movie").suffix == ".mp4"
       and FL.path("pdf").stat().st_size > 100_000 and FL.path("movie").stat().st_size > 100_000)
    empty = OUT / "empty"
    empty.mkdir()
    ok("A a folder without them: no entries, nothing to open",
       FL.entries(empty) == [] and FL.path("pdf", empty) is None
       and FL.open_guide("pdf", empty) is False)
    ok("A an unknown kind gives nothing", FL.path("poster") is None
       and FL.open_guide("poster") is False)
    seen = []
    real = platforms.open_path
    platforms.open_path = lambda p: (seen.append(str(p)) or True)
    try:
        r1, r2 = FL.open_guide("pdf"), FL.open_guide("movie")
    finally:
        platforms.open_path = real
    ok("A opening hands the PDF, then the movie, to the computer's own program",
       r1 and r2 and [Path(s).name for s in seen] ==
       ["PeterPiper - first look.pdf", "PeterPiper - first look.mp4"], str(seen))


def part_b(app):
    users.add_user("Ana")
    users.activate("Ana")
    from peterpiper.gui import setup as SU
    d = SU.SetupDialog()
    texts = [a.text() for a in d.btn_more.menu().actions() if not a.isSeparator()]
    ok("B More holds 'First look: picture guide (PDF)' and 'First look: 1-minute movie'",
       "First look: picture guide (PDF)" in texts and "First look: 1-minute movie" in texts,
       str(texts))
    ok("B each has a hover, and the other entries are as before",
       all(a.toolTip() for a in d._guide_actions) and len(d._guide_actions) == 2
       and set(d._more_actions) == {"batch", "templates", "export_profile", "import_profile",
                                    "find_work", "update_notice"})
    seen = []
    real = platforms.open_path
    platforms.open_path = lambda p: (seen.append(str(p)) or True)
    try:
        d._guide_actions[0].trigger()
    finally:
        platforms.open_path = real
    ok("B a click opens the PDF", [Path(s).suffix for s in seen] == [".pdf"], str(seen))
    d.close()
    real_folder = FL.FOLDER
    FL.FOLDER = OUT / "empty"
    try:
        d2 = SU.SetupDialog()
        t2 = [a.text() for a in d2.btn_more.menu().actions() if not a.isSeparator()]
        ok("B without the files the menu has no 'First look' entry (and no empty gap)",
           not any("First look" in t for t in t2) and d2._guide_actions == []
           and not any(a.isSeparator() and b.isSeparator() for a, b in
                       zip(d2.btn_more.menu().actions(), d2.btn_more.menu().actions()[1:])),
           str(t2))
        d2.close()
    finally:
        FL.FOLDER = real_folder


def part_b2(app):
    """The analysis window's Help menu holds the same two entries."""
    src = (REPO / "app" / "peterpiper" / "gui" / "clickwin.py").read_text(encoding="utf-8")
    i = src.index('addMenu("&Help")')
    block = src[i:i + 1400]
    ok("B Help (analysis window): the First look entries are added right after 'Show the "
       "guide again'",
       "firstlook.add_to_menu(h, self)" in block
       and block.index("Show the guide again") < block.index("firstlook.add_to_menu")
       < block.index("About PeterPiper"))
    from PySide6.QtWidgets import QMenu
    m = QMenu()
    acts = FL.add_to_menu(m, None)
    ok("B ... as two menu entries with a hover each",
       [a.text() for a in acts] == ["First look: picture guide (PDF)",
                                    "First look: 1-minute movie"]
       and all(a.toolTip() for a in acts))


def part_c():
    import build_zip as bz
    ship = [f for f in bz.files_to_ship() if f.startswith("docs/guide/")]
    ok("C the zip ships the guide's PDF and MP4, not its GIF",
       sorted(Path(f).suffix for f in ship) == [".mp4", ".pdf"], str(ship))


def main():
    app = QApplication.instance() or QApplication([])
    part_a()
    part_b(app)
    part_b2(app)
    part_c()
    print(f"\n{N[0] - len(FAILS)} / {N[0]} checks passed")
    for f in FAILS:
        print("  FAILED:", f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
