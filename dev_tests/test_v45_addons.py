"""
Developer test (not shipped): PeterPiper 4.5 - addons (addons.py, gui/addonswin.py).
Made-up addons only (written here into the test's own folder). No lab data.

    PYTHONIOENCODING=utf-8 MPLBACKEND=Agg QT_QPA_PLATFORM=offscreen \
    QT_QPA_FONTDIR=C:/Windows/Fonts python dev_tests/test_v45_addons.py

A) THE RULES (no window)
   what is not an addon is refused in plain words; adding copies the folder (the
   chosen folder is not changed) and starts it; the addon hears PeterPiper's events
   and has a small store of its own per user; an addon that fails cannot disturb
   anything; changed files: not started, shown as 'changed since you added it';
   adding it again replaces it; remove stops it, bins the folder and keeps what it
   stored; two addons with a file of the same name do not get mixed up
B) THE WINDOW
   empty list; a folder that is no addon: one line, nothing added; the one question
   before anything is copied; Open / Read me / Remove (two clicks); a changed
   addon's row; nothing cut off; the start window's 'Addons' button
C) THE DOWNLOAD
   no addon is packed into PeterPiper's zip
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
OUT = REPO / "_out" / "v45_addons"
SHOTS = REPO / "_out" / "shots"
shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir(parents=True)
SHOTS.mkdir(parents=True, exist_ok=True)
os.environ["PETERPIPER_HOME"] = str(OUT / "home")
os.environ["PETERPIPER_RESULTS"] = str(OUT / "PeterPiper results")
os.environ["PETERPIPER_NO_UPDATE_CHECK"] = "1"
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLBACKEND", "Agg")
sys.path.insert(0, str(REPO / "app"))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:                                                  # noqa: BLE001
    pass

from PySide6.QtWidgets import (QApplication, QLabel, QMessageBox,      # noqa: E402
                               QPushButton, QWidget)

APP = QApplication.instance() or QApplication([])

from peterpiper import addons as AD                                    # noqa: E402
from peterpiper import events                                          # noqa: E402
from peterpiper import platforms                                       # noqa: E402
from peterpiper import userprefs                                       # noqa: E402
from peterpiper.gui import addonswin as AW                             # noqa: E402
from peterpiper.gui import theme as TH                                 # noqa: E402
from peterpiper.gui import widgets as W                                # noqa: E402

RESULTS = []
QMessageBox.exec = lambda self: 0
for _n in ("information", "warning", "critical"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Ok))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
W.base_font_pt()
TH.apply(APP, "midnight", max(10.0, W.base_font_pt() + 1.0))
PARTS = [a.upper() for a in sys.argv[1:]] or ["A", "B", "C"]
BINNED = []


def _no_bin(path, *a, **k):                       # (never the real Recycle Bin in a test)
    BINNED.append(str(path))
    shutil.rmtree(path, ignore_errors=True)
    return ""


platforms.move_to_trash = _no_bin


def ok(name, cond, extra=""):
    RESULTS.append((name, bool(cond)))
    print(f"{'PASS' if cond else 'FAIL'} {name}" + (f"  [{extra}]" if extra != "" else ""),
          flush=True)


def pump(sec=0.2):
    t = time.time()
    while time.time() - t < sec:
        APP.processEvents()
        time.sleep(0.005)


def fits(dlg):
    """'' when nothing is cut off (1366 x 768 with the task bar)."""
    bad = []
    if dlg.width() > 1366 or dlg.height() > 728:
        bad.append(f"window {dlg.width()} x {dlg.height()}")
    for c in dlg.findChildren(QWidget):
        if not c.isVisibleTo(dlg):
            continue
        p = c.parentWidget()
        g = c.geometry()
        if p is not None and (g.left() < -1 or g.top() < -1 or g.right() > p.width() + 1
                              or g.bottom() > p.height() + 1):
            bad.append(f"{type(c).__name__} '{getattr(c, 'text', lambda: '')()}' outside")
        if isinstance(c, (QLabel, QPushButton)) and c.text():
            if isinstance(c, QLabel) and (c.wordWrap() or "<" in c.text()):
                continue
            if isinstance(c, W.ElidedLabel):
                continue
            need = c.fontMetrics().horizontalAdvance(c.text().replace("&&", "&"))
            if need > c.width() + 2:
                bad.append(f"'{c.text()}' needs {need} px, has {c.width()}")
    return "; ".join(bad)


# ==========================================================================
#  Made-up addons
# ==========================================================================
ENTRY = '''\
from . import helper

STATE = {"api": None, "saves": 0}


def _on_saved(**kw):
    STATE["saves"] += 1
    d = STATE["api"].load()
    d["saves"] = d.get("saves", 0) + 1
    STATE["api"].save(d)


def _fails(**kw):
    raise RuntimeError("a listener that fails")


def start(api):
    STATE["api"] = api
    api.on("saved", _fails)
    api.on("saved", _on_saved)
    d = api.load()
    d["started"] = d.get("started", 0) + 1
    d["who"] = helper.WHO
    d["version"] = api.version
    d["peterpiper"] = api.peterpiper
    d["has_queue"] = api.part("batchqueue") is not None
    d["no_such_part"] = api.part("no_such_part") is None
    api.save(d)


def stop(api):
    d = api.load()
    d["stopped"] = d.get("stopped", 0) + 1
    api.save(d)


def open(api, parent):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QWidget
    w = QWidget(parent, Qt.Tool)
    w.setWindowTitle(api.name)
    w.show()
    return w
'''


def make_addon(root: Path, aid="example", name="Example addon", version="0.3",
               about="Counts how often you save", code=ENTRY, readme=True, **more) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    d = dict(id=aid, name=name, version=version, about=about, author="A. Tester",
             licence="MIT")
    d.update(more)
    (root / "addon.json").write_text(json.dumps(d), encoding="utf-8")
    (root / "addon.py").write_text(code, encoding="utf-8")
    (root / "helper.py").write_text(f'WHO = "{aid}"\n', encoding="utf-8")
    if readme:
        (root / "README.md").write_text(f"# {name}\n\nIt counts how often you save.\n",
                                        encoding="utf-8")
    return root


def restart():
    """As if PeterPiper was closed and started again."""
    AD.stop_all()
    AD._problems.clear()
    return AD.start_all()


def why(src) -> str:
    try:
        AD.read_manifest(src)
    except AD.AddonError as exc:
        return str(exc)
    return ""


# ==========================================================================
#  A) the rules
# ==========================================================================
def part_a():
    src = OUT / "src"
    good = make_addon(src / "example")
    (src / "empty").mkdir(parents=True)
    ok("A1 a folder without addon.json is not an addon - said in plain words",
       "not an addon" in why(src / "empty") and "addon.json" in why(src / "empty"),
       why(src / "empty"))
    bad = make_addon(src / "badjson")
    (bad / "addon.json").write_text("{not json", encoding="utf-8")
    ok("A1 an unreadable addon.json", "cannot be read" in why(bad), why(bad))
    ok("A1 an id with other characters", "no usable id" in why(make_addon(src / "badid", aid="My Addon")))
    ok("A1 no name / version", "name and a version" in why(make_addon(src / "noname", name="")))
    ok("A1 the entry file is missing",
       "entry file (main.py)" in why(make_addon(src / "noentry", entry="main.py")))
    ok("A1 no Read me", "Read me" in why(make_addon(src / "noreadme", readme=False)))
    ok("A1 a file is not a folder", "not a folder" in why(good / "addon.json"))
    newer = make_addon(src / "newer", aid="newer", needs="99.0")
    try:
        AD.add(newer)
        said = ""
    except AD.AddonError as exc:
        said = str(exc)
    ok("A1 an addon for a newer PeterPiper is not added", "needs PeterPiper 99.0" in said, said)
    ok("A1 nothing was added by looking", AD.listing() == [] and not (AD.folder() / "newer").exists())

    before = sorted(p.name for p in good.iterdir())
    print0 = AD.fingerprint(good)
    row = AD.add(good)
    home = AD.folder() / "example"
    ok("A2 added: copied into PeterPiper's own Addons folder, the chosen folder unchanged",
       home.is_dir() and (home / "addon.py").is_file() and (home / "README.md").is_file()
       and sorted(p.name for p in good.iterdir() if p.name != "__pycache__") == before
       and AD.fingerprint(good) == print0, str(home))
    ok("A2 it is listed with its name, version and one line, and it runs",
       row["name"] == "Example addon" and row["version"] == "0.3" and row["state"] == AD.OK
       and row["note"] == "Counts how often you save" and row["running"] and row["can_open"],
       {k: row.get(k) for k in ("name", "version", "state", "note", "running", "can_open")})
    store = userprefs.load("addon_example")
    ok("A2 start(api) ran: its own store, its version, PeterPiper's version, a part of "
       "PeterPiper (and None for one that does not exist)",
       store.get("started") == 1 and store.get("who") == "example" and store.get("version") == "0.3"
       and store.get("peterpiper") == AD.__version__ and store.get("has_queue") is True
       and store.get("no_such_part") is True, store)
    ok("A2 the store is a file of its own in the user's PeterPiper folder",
       userprefs.path("addon_example").is_file()
       and userprefs.path("addon_example").parent == Path(os.environ["PETERPIPER_HOME"]))
    (home / "__pycache__").mkdir(exist_ok=True)
    (home / "__pycache__" / "made_up.cpython-311.pyc").write_bytes(b"x")
    ok("A2 the same files give the same fingerprint; __pycache__ does not count",
       AD.fingerprint(home) == print0)

    events.emit("saved", nd2="made_up.nd2", path="x", n_cells=3)
    events.emit("saved", nd2="made_up.nd2", path="x", n_cells=3)
    ok("A3 it hears PeterPiper's events; one of its listeners failing disturbs nothing",
       userprefs.load("addon_example").get("saves") == 2, userprefs.load("addon_example"))

    other = make_addon(src / "other", aid="other", name="Other addon", version="1.0",
                       about="Another one")
    AD.add(other)
    ok("A4 two addons with a file of the same name do not get mixed up",
       userprefs.load("addon_other").get("who") == "other"
       and userprefs.load("addon_example").get("who") == "example"
       and sorted(a["id"] for a in AD.listing() if a["running"]) == ["example", "other"])

    broken = make_addon(src / "broken", aid="broken", name="Broken addon",
                        code="def start(api):\n    raise ValueError('boom')\n")
    r = AD.add(broken)
    ok("A5 an addon that fails at its start: noted, not running, nothing else disturbed",
       r["state"] == AD.PROBLEM and "could not start" in r["note"] and "boom" in r["note"]
       and not r["running"] and AD.get("example")["running"], r.get("note"))
    nostart = make_addon(src / "nostart", aid="nostart", name="No start", code="X = 1\n")
    r2 = AD.add(nostart)
    ok("A5 an entry file without start(api): said so", r2["state"] == AD.PROBLEM
       and "no start(api)" in r2["note"], r2.get("note"))
    AD.remove("broken")
    AD.remove("nostart")

    ran = restart()
    ok("A6 at the next start the unchanged addons start again",
       ran == ["example", "other"] and userprefs.load("addon_example").get("started") == 2
       and userprefs.load("addon_example").get("stopped") == 1, ran)

    AD.stop_all()
    with open(home / "helper.py", "a", encoding="utf-8") as f:
        f.write("WHO = 'someone else'\n")
    ran = restart()
    row = AD.get("example")
    ok("A7 files changed since it was added: NOT started, shown as 'changed since you added it'",
       ran == ["other"] and row["state"] == AD.CHANGED and not row["running"]
       and not row["can_open"] and row["note"] == "Its files are not the ones you added"
       and AD.CHANGED_WORDS == "changed since you added it"
       and userprefs.load("addon_example").get("started") == 2, (ran, row["state"]))
    events.emit("saved", nd2="made_up.nd2", path="x", n_cells=3)
    ok("A7 ... and it hears nothing", userprefs.load("addon_example").get("saves") == 2)

    make_addon(good, version="0.4")
    row = AD.add(good)
    ok("A8 adding it again replaces it (the old folder goes to the bin) and it runs",
       row["state"] == AD.OK and row["version"] == "0.4" and row["running"]
       and any(Path(b).name == "example" for b in BINNED)
       and userprefs.load("addon_example").get("who") == "example", row["state"])
    try:
        AD.add(home)
        said = ""
    except AD.AddonError as exc:
        said = str(exc)
    ok("A8 PeterPiper's own copy cannot be added as a new addon", "own copy" in said, said)

    n_saves = userprefs.load("addon_example").get("saves", 0)
    ok("A9 remove: stopped, the folder binned, off the list",
       AD.remove("example") and not home.exists() and AD.get("example") is None
       and "pp_addon_example" not in sys.modules
       and not any(k.startswith("pp_addon_example") for k in sys.modules))
    events.emit("saved", nd2="made_up.nd2", path="x", n_cells=3)
    after = userprefs.load("addon_example")
    ok("A9 it no longer hears anything; what it kept for the user stays",
       after.get("saves", 0) == n_saves and after.get("stopped", 0) >= 2
       and userprefs.path("addon_example").is_file(), after)
    AD.remove("other")
    ok("A9 nothing left", AD.listing() == [] and not AD._running)


# ==========================================================================
#  B) the window
# ==========================================================================
def part_b():
    for a in AD.listing():
        AD.remove(a["id"])
    src = OUT / "src_b"
    good = make_addon(src / "example")
    parent = QWidget()
    parent.resize(1366, 728)
    dlg = AW.AddonsDialog(parent)
    dlg.show()
    pump(0.2)
    texts = [c.text() for c in dlg.findChildren(QLabel)]
    ok("B1 an empty list: the opening words, 'Nothing added yet.', 'Add an addon…', 'Close'",
       dlg.windowTitle() == "Addons" and AW.INTRO in texts and AW.EMPTY in texts
       and dlg.btn_add.text() == "Add an addon…" and dlg.btn_close.text() == "Close"
       and "add only addons from someone you trust" in AW.INTRO and fits(dlg) == "", fits(dlg))
    (src / "empty").mkdir(parents=True)
    ok("B2 a folder that is no addon: one line says why, nothing is added, no question",
       dlg.offer(str(src / "empty")) is False and "not an addon" in dlg.lbl_msg.text()
       and dlg.lbl_msg.isVisibleTo(dlg) and not dlg.ask.isVisibleTo(dlg) and AD.listing() == [],
       dlg.lbl_msg.text())
    picked = []
    AW.choose_folder = lambda p: picked.append(1) or str(good)
    dlg.btn_add.click()
    pump(0.1)
    ok("B3 'Add an addon…': the folder is asked for, then ONE question in the window itself, "
       "with the words that it is a program",
       picked == [1] and dlg.ask.isVisibleTo(dlg) and dlg.lbl_ask.text() == "Add 'Example addon' 0.3?"
       and dlg.btn_yes.text() == "Add it" and dlg.btn_no.text() == "Not now"
       and "It is a program" in AW.TRUST and AD.listing() == [] and fits(dlg) == "",
       (dlg.lbl_ask.text(), fits(dlg)))
    dlg.grab().save(str(SHOTS / "v45_addons_ask.png"))
    dlg.btn_no.click()
    ok("B3 'Not now': nothing is added", not dlg.ask.isVisibleTo(dlg) and AD.listing() == []
       and not (AD.folder() / "example").exists())
    dlg.btn_add.click()
    dlg.btn_yes.click()
    pump(0.2)
    row = dlg.rows[0] if dlg.rows else {}
    ok("B3 'Add it': the row - name, version, one line; who made it on hover",
       len(dlg.rows) == 1 and row["w_name"].text() == "Example addon"
       and row["w_note"].text() == "Counts how often you save"
       and "By A. Tester." in row["w_name"].toolTip() and "Licence: MIT." in row["w_name"].toolTip(),
       [r["w_name"].text() for r in dlg.rows])
    ok("B3 ... its buttons, and the line that it runs",
       [row[b].text() for b in ("b_open", "b_read", "b_remove")] == ["Open", "Read me", "Remove"]
       and row["b_open"].isEnabled() and "added and running" in dlg.lbl_msg.text()
       and fits(dlg) == "", (dlg.lbl_msg.text(), fits(dlg)))
    other = make_addon(src / "other", aid="other", name="Other addon", version="1.0",
                       about="Another one", code="def start(api):\n    pass\n")
    dlg.offer(str(other))
    dlg.btn_yes.click()
    pump(0.2)
    names = [r["w_name"].text() for r in dlg.rows]
    o = next(r for r in dlg.rows if r["id"] == "other")
    ok("B4 an addon without a window of its own: 'Open' is off, with the reason on hover",
       names == ["Example addon", "Other addon"] and not o["b_open"].isEnabled()
       and "no window of its own" in o["b_open"].toolTip(), names)
    rd = AW.ReadmeDialog(dlg, dlg.rows[0])
    ok("B5 'Read me' shows the addon's own text",
       "counts how often you save" in rd.view.toPlainText().lower()
       and rd.windowTitle() == "Example addon - Read me", rd.view.toPlainText()[:60])
    rd.close()
    # a changed addon
    AD.stop_all()
    with open(AD.folder() / "other" / "helper.py", "a", encoding="utf-8") as f:
        f.write("# changed\n")
    restart()
    dlg._fill()
    pump(0.2)
    o = next(r for r in dlg.rows if r["id"] == "other")
    ok("B6 a changed addon's row: 'changed since you added it', 'Its files are not the ones "
       "you added', Open off",
       o["w_tag"] is not None and o["w_tag"].text() == "changed since you added it"
       and o["w_note"].text().startswith("Its files are not") and not o["b_open"].isEnabled()
       and "not started" in o["w_tag"].toolTip() and fits(dlg) == "", fits(dlg))
    dlg.grab().save(str(SHOTS / "v45_addons.png"))
    # replace
    make_addon(good, version="0.5")
    dlg.offer(str(good))
    ok("B7 the same addon again: 'Replace ... with ...?'",
       dlg.lbl_ask.text() == "Replace 'Example addon' 0.3 with 'Example addon' 0.5?"
       and dlg.btn_yes.text() == "Replace it", dlg.lbl_ask.text())
    dlg.btn_yes.click()
    pump(0.2)
    ok("B7 replaced", AD.get("example")["version"] == "0.5" and AD.get("example")["running"])
    # remove: two clicks
    o = next(r for r in dlg.rows if r["id"] == "other")
    o["b_remove"].click()
    ok("B8 'Remove': the first click only asks", o["b_remove"].text() == "Really remove?"
       and AD.get("other") is not None)
    o["b_remove"].click()
    pump(0.2)
    ok("B8 the second click removes it", AD.get("other") is None
       and [r["id"] for r in dlg.rows] == ["example"] and "is removed" in dlg.lbl_msg.text(),
       dlg.lbl_msg.text())
    # open
    e = dlg.rows[0]
    e["b_open"].click()
    pump(0.2)
    ok("B9 'Open': this window closes and the addon's own window is there",
       not dlg.isVisible() and dlg.opened is not None and dlg.opened.windowTitle() == "Example addon"
       and dlg.open_id == "example", dlg.opened)
    try:
        dlg.opened.close()
    except Exception:                                              # noqa: BLE001
        pass
    # the start window
    from peterpiper.gui.setup import SetupDialog
    s = SetupDialog()
    s.resize(1366, 740)
    s.show()
    pump(0.3)
    b = s.btn_addons
    foot = [x for x in (s.btn_saved, s.btn_update, s.btn_more, s.btn_addons)]
    ok("B10 the start window: an 'Addons' button at its foot, beside 'More', shown whole",
       b.text() == "Addons" and b.isVisibleTo(s)
       and b.fontMetrics().horizontalAdvance(b.text()) <= b.width()
       and b.geometry().left() >= s.btn_more.geometry().right()
       and all(x.geometry().right() <= x.parentWidget().width() for x in foot)
       and "None comes with PeterPiper" in b.toolTip(), (b.text(), b.width()))
    last = s.theme_more if hasattr(s, "theme_more") else s.cmb_theme
    ok("B10 the foot still fits at 1366 px: its last part is inside the window",
       last.mapTo(s, last.rect().bottomRight()).x() <= s.width(),
       (last.mapTo(s, last.rect().bottomRight()).x(), s.width()))
    s.grab().save(str(SHOTS / "v45_addons_start.png"))
    s.close()
    for a in AD.listing():
        AD.remove(a["id"])


# ==========================================================================
#  C) the download
# ==========================================================================
def part_c():
    sys.path.insert(0, str(REPO / "build"))
    import build_zip as BZ
    files = BZ.files_to_ship()
    ok("C1 no addon is packed into PeterPiper's zip (the 'addons' folder is skipped)",
       "addons" in BZ.SKIP_DIRS and not any(f.startswith("addons/") for f in files)
       and any(f.startswith("app/peterpiper/") for f in files), len(files))


def main():
    for part, fn in (("A", part_a), ("B", part_b), ("C", part_c)):
        if part in PARTS:
            print(f"--- {part}", flush=True)
            fn()
    bad = [n for n, good in RESULTS if not good]
    print(f"\n{len(RESULTS) - len(bad)}/{len(RESULTS)} checks passed"
          + (f" - {len(bad)} failures" if bad else ""))
    for n in bad:
        print("  FAILED:", n)
    return 1 if bad else 0


if __name__ == "__main__":
    code = main()
    sys.stdout.flush()
    sys.exit(code)
