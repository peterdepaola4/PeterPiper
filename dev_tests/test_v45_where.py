"""
Developer test (not shipped): PeterPiper 4.5 - 'What goes where': one table for this
computer, your copy folder and the lab folder (cloud.py, transfers.py, outlog.py,
gui/storagedlg.py, gui/serverpanel.py, gui/outlogdlg.py, gui/exportdlg.py).
Made-up folders and names only, all under _out (no real cloud, no network).

    PYTHONIOENCODING=utf-8 MPLBACKEND=Agg QT_QPA_PLATFORM=offscreen \
    QT_QPA_FONTDIR=C:/Windows/Fonts python dev_tests/test_v45_where.py

A) THE RULES (no window)
   nothing changes until a rule is changed (the whole results folder still goes to
   the copy folder; saves and exports to the lab folder); the kind of each file;
   the copy folder and the lab folder each follow their own rule per kind; the one
   call after Compare results or a saved graph (transfers.after_written); nothing
   at a place is replaced or deleted; the list of what was sent and its words; the
   profile's back-up zip and its places; the source files are never changed
B) THE WINDOW
   the table (columns, rows, 'always' / 'never'), a place that is not chosen has
   its boxes greyed out with what to do first; a row's or a column's name ticks
   all of it; choosing folders; Save / Cancel; the profile block (the switches and
   the facts without a switch); 'Last sent' and 'Show what was sent'; every control
   has a hover text; nothing cut off on a 1366 x 768 screen; screenshots
C) THE OTHER WINDOWS
   the Lab tab says in plain words what goes to the lab folder and opens the table;
   Saved files has 'Also copied to'; the export window's one line; the analysis
   window's second copy is on the list of what was sent and 'Save this graph'
   makes the one call
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
OUT = REPO / "_out" / "v45_where"
SHOTS = REPO / "_out" / "shots"
shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir(parents=True)
SHOTS.mkdir(parents=True, exist_ok=True)
os.environ["PETERPIPER_HOME"] = str(OUT / "home")
os.environ["PETERPIPER_CLOUD_HOME"] = str(OUT / "cloudhome")
os.environ["PETERPIPER_RESULTS"] = str(OUT / "PeterPiper results")
os.environ["PETERPIPER_NO_UPDATE_CHECK"] = "1"
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLBACKEND", "Agg")
os.environ.setdefault("MPLCONFIGDIR", str(OUT / "home" / "mpl"))
sys.path.insert(0, str(REPO / "app"))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:                                                  # noqa: BLE001
    pass

from PySide6.QtWidgets import (QAbstractScrollArea, QApplication, QCheckBox,  # noqa: E402
                               QGroupBox, QLabel, QMessageBox, QPushButton, QWidget)

APP = QApplication.instance() or QApplication([])

from peterpiper import cloud as C                                      # noqa: E402
from peterpiper import labshare as L                                   # noqa: E402
from peterpiper import outlog                                          # noqa: E402
from peterpiper import tasks as T                                      # noqa: E402
from peterpiper import transfers as X                                  # noqa: E402
from peterpiper import userprefs as UP                                 # noqa: E402
from peterpiper import users                                           # noqa: E402
from peterpiper.gui import theme as TH                                 # noqa: E402
from peterpiper.gui import widgets as W                                # noqa: E402

RESULTS = []
BOXES = []
QMessageBox.exec = lambda self: 0
for _n in ("information", "warning", "critical"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: (BOXES.append(a[1:3]),
                                                           QMessageBox.Ok)[1]))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
W.base_font_pt()
TH.apply(APP, "midnight", max(10.0, W.base_font_pt() + 1.0))
PARTS = [a.upper() for a in sys.argv[1:]] or ["A", "B", "C"]

CLOUD = OUT / "cloudhome"
LAB = CLOUD / "Box" / "Lab share" / "PeterPiper lab"
DRIVE = OUT / "my drive" / "Microscope copies"
MOVIE = "dish 1"


def ok(name, cond, extra=""):
    RESULTS.append((name, bool(cond)))
    print(f"{'PASS' if cond else 'FAIL'} {name}" + (f"  [{extra}]" if extra != "" else ""),
          flush=True)


def pump(sec=0.2):
    t = time.time()
    while time.time() - t < sec:
        APP.processEvents()
        time.sleep(0.005)


def write(p: Path, data: bytes, t: float = None) -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    if t is not None:
        os.utime(p, (t, t))
    return p


def files_in(folder) -> dict:
    folder = Path(folder)
    if not folder.exists():
        return {}
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*")
            if p.is_file() and p.name != C.COPY_MANIFEST}


def make_results(where: Path, movie: str = MOVIE):
    """A made-up movie and its results folder: an autosave, a SAVE, an export with
    a table, a graph and a big picture, a saved graph and a comparison."""
    nd2 = write(where / f"{movie}.nd2", b"movie bytes " * 50)
    res = Path(users.output_dir(str(nd2)))
    write(res / "PeterPiper_sessions" / f"{movie}_session.npz", b"auto 1", 1_780_000_000)
    write(res / f"{movie}_ROIs.npz", b"saved", 1_780_000_100)
    exp = res / "Export_2026-12-01_10-00-00"
    write(exp / "Nucleus" / f"{movie}_nucleus.xlsx", b"xlsx", 1_780_000_200)
    write(exp / "Nucleus" / "Graphs" / "ratio.png", b"a graph of the export", 1_780_000_210)
    write(exp / "Raw TIFFs" / f"{movie}_GFP_t001.tif", b"tiff" * 200, 1_780_000_220)
    write(res / "Graphs" / f"{movie}_graph.png", b"a saved graph", 1_780_000_300)
    write(res / "Comparisons" / "Compare_two.prism", b"a comparison", 1_780_000_400)
    return nd2, res


SAVES = {"PeterPiper_sessions/dish 1_session.npz", "dish 1_ROIs.npz"}
EXPORTS = {"Export_2026-12-01_10-00-00/Nucleus/dish 1_nucleus.xlsx",
           "Export_2026-12-01_10-00-00/Nucleus/Graphs/ratio.png"}
PICTURES = {"Export_2026-12-01_10-00-00/Raw TIFFs/dish 1_GFP_t001.tif"}
COMPARE = {"Graphs/dish 1_graph.png", "Comparisons/Compare_two.prism"}
EVERY = SAVES | EXPORTS | PICTURES | COMPARE


def start_user() -> str:
    if "Test User" not in users.all_users():
        users.add_user("Test User")
    users.activate("Test User")
    return users.folder_name("Test User")


def connect_lab() -> Path:
    if not L.linked_folder():
        L.setup_lab_folder(LAB, "Test lab", "Test User")
        L.connect(LAB, "Test User")
    return LAB / "People" / users.folder_name("Test User")


# ==========================================================================
#  A) the rules
# ==========================================================================
def part_a():
    print("\n=== A) the rules ===", flush=True)
    me = start_user()

    # ---- nothing changes until a rule is changed
    ok("A at first every kind goes to the copy folder (the whole results folder, as before)",
       C.copy_rules() == {"saves": True, "exports": True, "pictures": True, "compare": True}
       and C.copy_include() is None, C.copy_rules())
    ok("A at first the lab folder gets what it got before 4.5: saves, and with the "
       "exports their big pictures and the Compare results - not the movies",
       X.lab_rules() == {"saves": True, "exports": True, "pictures": True,
                         "compare": True, "movies": False}, X.lab_rules())
    UP.set_server_option("upload_exports", False)
    ok("A ... the two new kinds follow the exports until they are chosen themselves",
       X.lab_rules() == {"saves": True, "exports": False, "pictures": False,
                         "compare": False, "movies": False}, X.lab_rules())
    UP.set_server_option("upload_pictures", True)
    ok("A ... a kind that was chosen keeps its own answer",
       X.lab_rules()["pictures"] is True and X.lab_rules()["compare"] is False,
       X.lab_rules())
    _d = UP.load(UP.SERVER_TOPIC)
    _d.pop("upload_pictures", None)
    _d["upload_exports"] = True
    UP.save(UP.SERVER_TOPIC, _d)
    ok("A the new switches are kept with the others (same file, same defaults)",
       UP.SERVER_DEFAULTS["upload_pictures"] is False
       and UP.SERVER_DEFAULTS["upload_compare"] is False
       and UP.SERVER_DEFAULTS["upload_saves"] is True
       and UP.SERVER_DEFAULTS["upload_exports"] is True
       and UP.SERVER_DEFAULTS["upload_movies"] is False)

    # ---- the kind of each file
    kinds = {rel: X.kind_of(rel) for rel in sorted(EVERY) + ["tiffs/dish 1_GFP_t001.tif",
                                                             "notes.pdf"]}
    ok("A the kind of each file: saves, exports, big pictures, Compare results and graphs",
       all(kinds[r] == "saves" for r in SAVES) and all(kinds[r] == "exports" for r in EXPORTS)
       and all(kinds[r] == "pictures" for r in PICTURES)
       and all(kinds[r] == "compare" for r in COMPARE)
       and kinds["tiffs/dish 1_GFP_t001.tif"] == "pictures" and kinds["notes.pdf"] == "other",
       kinds)
    ok("A a graph inside an export is part of the export (not a saved graph)",
       X.kind_of("Export_2026-12-01_10-00-00/Nucleus/Graphs/ratio.png") == "exports")

    # ---- the copy folder
    nd2, res = make_results(OUT / "a" / "data")
    before = files_in(nd2.parent)
    DRIVE.mkdir(parents=True)
    C.set_copy_root(DRIVE)
    r = C.keep_copy(nd2, res)
    dst = DRIVE / f"OUTPUT_{MOVIE}" / me
    ok("A copy folder, nothing changed: every result file is copied (as before 4.5)",
       r.ok and set(files_in(dst)) == EVERY, sorted(files_in(dst)))
    C.set_copy_rules(pictures=False, compare=False)
    drive2 = OUT / "my drive" / "Second try"
    drive2.mkdir(parents=True)
    C.set_copy_root(drive2)
    r = C.keep_copy(nd2, res, drive2)
    got = set(files_in(drive2 / f"OUTPUT_{MOVIE}" / me))
    ok("A big pictures and Compare results unticked: they stay off the copy folder",
       r.ok and got == SAVES | EXPORTS, sorted(got))
    C.set_copy_rules(saves=False, exports=False, pictures=True, compare=False)
    r = C.keep_copy(nd2, res)
    got = set(files_in(drive2 / f"OUTPUT_{MOVIE}" / me))
    ok("A ... ticked again: the big pictures follow at the next copy (nothing else new)",
       r.ok and got == SAVES | EXPORTS | PICTURES and len(r.copied) == 1, r.summary())
    other = OUT / "a" / "any other folder"
    r = C.keep_copy(nd2, res, other)
    ok("A a copy to any other folder (a back-up) still takes everything",
       r.ok and set(files_in(other / f"OUTPUT_{MOVIE}" / me)) == EVERY)
    ok("A the movie is never copied", not [p for p in (OUT / "my drive").rglob("*.nd2")])
    C.set_copy_rules(saves=True, exports=True, pictures=True, compare=True)
    C.set_copy_root(DRIVE)
    st = json.loads(UP.path(C.TOPIC).read_text(encoding="utf-8"))
    ok("A the copy folder's rules are kept where the copy folder is kept",
       st.get("copy_root") and all(st.get("copy_" + k) is True for k in C.COPY_KINDS), st)

    # ---- the lab folder
    pd = connect_lab()
    cen = T.TaskCenter()
    UP.set_server_option("upload_pictures", False)
    UP.set_server_option("upload_compare", False)
    ts = X.on_results_written(nd2, res, "export", center=cen)
    cen.wait_all(30)
    lab_res = pd / "Results" / f"OUTPUT_{MOVIE}" / me
    lab_exp = pd / "Exports" / f"OUTPUT_{MOVIE}" / me
    ok("A lab folder, big pictures and Compare results unticked: saves to Results, "
       "the export alone to Exports",
       len(ts) == 2 and all(t.state == T.DONE for t in ts)
       and set(files_in(lab_res)) == SAVES and set(files_in(lab_exp)) == EXPORTS,
       (sorted(files_in(lab_res)), sorted(files_in(lab_exp)),
        [(t.state, t.error) for t in ts]))
    UP.set_server_option("upload_pictures", True)
    ts = X.on_results_written(nd2, res, "export", center=cen)
    cen.wait_all(30)
    ok("A big pictures ticked for the lab folder: the TIFF goes with the export",
       set(files_in(lab_exp)) == EXPORTS | PICTURES, sorted(files_in(lab_exp)))
    UP.set_server_option("upload_compare", True)
    ts = X.on_results_written(nd2, res, "export", center=cen)
    cen.wait_all(30)
    ok("A Compare results and graphs ticked: they go to Exports too",
       set(files_in(lab_exp)) == EVERY - SAVES and set(files_in(lab_res)) == SAVES,
       sorted(files_in(lab_exp)))
    for k in ("upload_saves", "upload_exports", "upload_pictures", "upload_compare"):
        UP.set_server_option(k, False)
    ok("A every kind unticked for the lab folder: nothing is started",
       X.on_results_written(nd2, res, "export", center=cen) == []
       and X.on_results_written(nd2, res, "autosave", center=cen) == [])
    UP.set_server_option("upload_saves", True)
    UP.set_server_option("upload_exports", True)
    ok("A the movie goes to the lab folder only when ticked",
       not (pd / "Movies" / nd2.name).exists())
    UP.set_server_option("upload_movies", True)
    ts = X.on_results_written(nd2, res, "save", center=cen)
    cen.wait_all(30)
    ok("A ... ticked: the .nd2 is in People/<me>/Movies",
       (pd / "Movies" / nd2.name).is_file())
    UP.set_server_option("upload_movies", False)

    # ---- the one call after Compare results or a saved graph
    nd2b, resb = make_results(OUT / "a" / "data two", "dish 2")
    graph = write(resb / "Graphs" / "dish 2_ratio.png", b"a new graph", 1_780_001_000)
    comp = [write(resb / "Comparisons" / n, n.encode(), 1_780_001_100)
            for n in ("Compare_a.prism", "Compare_a.png")]
    ts = X.after_written([str(graph)], kind="compare", center=cen, wait=True)
    cen.wait_all(30)
    dstb = DRIVE / "OUTPUT_dish 2" / me
    ok("A after_written: a saved graph goes to the copy folder, at its own place",
       len(ts) == 1 and ts[0].state == T.DONE and ts[0].kind == "copy"
       and (dstb / "Graphs" / "dish 2_ratio.png").read_bytes() == b"a new graph"
       and set(files_in(dstb)) == {"Graphs/dish 2_ratio.png"},
       (sorted(files_in(dstb)), [(t.state, t.error) for t in ts]))
    ok("A ... not to the lab folder while that is unticked",
       not (pd / "Exports" / "OUTPUT_dish 2").exists())
    UP.set_server_option("upload_compare", True)
    ts = X.after_written([str(p) for p in comp], kind="compare", center=cen, wait=True)
    cen.wait_all(30)
    labb = pd / "Exports" / "OUTPUT_dish 2" / me
    ok("A after_written: Compare results go to both places once both are ticked",
       sorted(t.kind for t in ts) == ["copy", "upload"]
       and all(t.state == T.DONE for t in ts)
       and set(files_in(labb)) == {"Comparisons/Compare_a.prism", "Comparisons/Compare_a.png"}
       and (dstb / "Comparisons" / "Compare_a.prism").is_file(),
       (sorted(files_in(labb)), [(t.state, t.error) for t in ts]))
    ts = X.after_written([str(p) for p in comp], kind="compare", center=cen, wait=True)
    cen.wait_all(30)
    n_sent = len(outlog.sent_entries())
    ok("A the same files again: nothing is copied twice, nothing gets a second name",
       all(t.state == T.DONE and t.result == 0 for t in ts)
       and set(files_in(labb)) == {"Comparisons/Compare_a.prism", "Comparisons/Compare_a.png"})
    write(dstb / "Comparisons" / "Compare_a.png", b"changed by hand there", 1_780_002_000)
    write(comp[1], b"saved again, different", 1_780_003_000)
    ts = X.after_written(str(comp[1]), kind="compare", center=cen, wait=True)
    cen.wait_all(30)
    got = files_in(dstb / "Comparisons")
    ok("A a different file of that name at the place is kept; the copy gets _2",
       got.get("Compare_a.png") == b"changed by hand there"
       and got.get("Compare_a_2.png") == b"saved again, different", sorted(got))
    got = files_in(labb / "Comparisons")
    ok("A ... where PeterPiper's own earlier copy is untouched, the file saved again "
       "takes its place (no second name)",
       got.get("Compare_a.png") == b"saved again, different" and len(got) == 2, sorted(got))
    write(comp[0], b"the comparison, saved again", 1_780_004_000)
    ts = X.after_written([str(comp[0])], kind="compare", center=cen, wait=True)
    cen.wait_all(30)
    got = files_in(dstb / "Comparisons")
    ok("A ... the same in the copy folder",
       got.get("Compare_a.prism") == b"the comparison, saved again"
       and "Compare_a_2.prism" not in got and len(got) == 3, sorted(got))
    r = C.keep_copy(nd2b, resb)
    ok("A the copy of the whole results folder afterwards finds these files done "
       "(nothing twice)",
       r.ok and set(files_in(dstb)) == set(files_in(resb)) | {"Comparisons/Compare_a_2.png"}
       and not [s for s, _d in r.copied
                if Path(s).name in ("dish 2_ratio.png", "Compare_a.prism", "Compare_a.png")],
       sorted(files_in(dstb)))
    loose = OUT / "a" / "figures" / "Figure 2"
    lf = [write(loose / "Average_groups.prism", b"average"),
          write(loose / "Average_groups.csv", b"table")]
    ts = X.after_written(str(loose), kind="compare", center=cen, wait=True)
    cen.wait_all(30)
    ok("A Compare results saved outside a results folder (given as their folder) go to "
       "'Compare and graphs'/<their folder>",
       set(files_in(DRIVE / X.LOOSE_DIR / "Figure 2")) == {"Average_groups.prism",
                                                           "Average_groups.csv"}
       and set(files_in(pd / "Exports" / X.LOOSE_DIR / "Figure 2")) == {
           "Average_groups.prism", "Average_groups.csv"},
       sorted(files_in(DRIVE / X.LOOSE_DIR)))
    C.set_copy_rules(compare=False)
    UP.set_server_option("upload_compare", False)
    extra = write(loose / "Later.prism", b"later")
    ok("A Compare results unticked for both places: the call starts nothing",
       X.after_written([str(extra)], kind="compare", center=cen, wait=True) == []
       and not (DRIVE / X.LOOSE_DIR / "Figure 2" / "Later.prism").exists())
    C.set_copy_rules(compare=True)
    t0 = time.time()
    back = X.after_written([str(extra)], kind="compare")
    quick = time.time() - t0
    t1 = time.time()
    while not (DRIVE / X.LOOSE_DIR / "Figure 2" / "Later.prism").is_file() \
            and time.time() - t1 < 20:
        time.sleep(0.05)
    ok("A the call returns at once and the copy is made in the background",
       back == [] and quick < 1.0
       and (DRIVE / X.LOOSE_DIR / "Figure 2" / "Later.prism").is_file(), f"{quick:.3f} s")
    ok("A a call with nothing to copy, or of no known kind, never fails",
       X.after_written([], wait=True) == [] and X.after_written(None, wait=True) == []
       and X.after_written([str(OUT / "a" / "not there.png")], wait=True) == []
       and X.after_written([str(extra)], kind="something else", wait=True) == [])
    ok("A nothing of the made-up results was changed by any copy",
       files_in(nd2.parent) == before)

    # ---- the list of what was sent
    sent = outlog.sent_entries()
    ok("A every finished copy is on the list: when, place, kinds, how many, from, to",
       len(sent) >= 8 and all(e.get("when") and e.get("place") in ("copy", "lab")
                              and e.get("kinds") and e.get("n") == sum(e["kinds"].values())
                              and e.get("source") and e.get("dest") for e in sent),
       len(sent))
    ok("A ... a copy that copied nothing is not on it", len(sent) > n_sent >= 1
       and not [e for e in sent if not e.get("n")])
    first_lab = [e for e in sent if e["place"] == "lab"][-1]
    ok("A ... the first upload: from the results folder, to its place under People/<me>",
       first_lab["kinds"] in ({"saves": 2}, {"exports": 2})
       and Path(first_lab["source"]) == res
       and Path(first_lab["dest"]) in (lab_res, lab_exp), first_lab)
    ok("A the list is this computer's own and next to the user's other data",
       outlog.sent_path().parent == outlog.log_path().parent
       and outlog.sent_path().name.startswith(".")
       and users.skip_in_profile(Path(outlog.sent_path().name)))
    now = datetime.now()
    ok("A the words: how long ago",
       outlog.ago_text((now - timedelta(seconds=20)).isoformat(), now) == "just now"
       and outlog.ago_text((now - timedelta(minutes=12)).isoformat(), now) == "12 minutes ago"
       and outlog.ago_text((now - timedelta(minutes=1)).isoformat(), now) == "1 minute ago"
       and outlog.ago_text((now.replace(hour=20) - timedelta(days=1)).isoformat(),
                           now.replace(hour=21)) == "yesterday"
       and outlog.ago_text("2026-11-03T10:00:00", datetime(2026, 12, 6, 9, 0)) == "on 3 Nov 2026")
    ok("A the words: what was sent",
       outlog.kinds_text({"exports": 3}) == "3 export files"
       and outlog.kinds_text({"saves": 1, "exports": 3}) == "1 save and 3 export files"
       and outlog.kinds_text({"movies": 1, "pictures": 2, "saves": 2})
       == "2 saves, 2 big pictures and 1 movie")
    keep = outlog.sent_path().read_text(encoding="utf-8")
    outlog.sent_path().unlink()
    ok("A 'Nothing sent yet' with an empty list", outlog.last_sent_text() == "Nothing sent yet")
    outlog.record_sent("lab", {"exports": 3}, res, lab_exp, [str(res / "a.xlsx")])
    ok("A 'Last sent': the newest copy in plain words",
       outlog.last_sent_text() == "3 export files to the lab folder, just now",
       outlog.last_sent_text())
    outlog.record_sent("copy", {"exports": 3}, res, dst, [str(res / "a.xlsx")])
    ok("A ... the same files to both places are said together",
       outlog.last_sent_text() == "3 export files to your copy folder and the lab folder, "
                                  "just now", outlog.last_sent_text())
    outlog.record_sent("copy", {"saves": 0}, res, dst, [])
    ok("A ... a copy of no files is not written down", len(outlog.sent_entries()) == 2)
    entry = dict(when="2026-12-01T10:00:00", kind="export", name="dish 1.nd2",
                 folder=str(res), files=[str(res / "a.xlsx"), str(res / "b.csv")])
    ok("A a save's own files tell where it was also copied",
       outlog.copied_to(entry) == ["copy", "lab"]
       and outlog.copied_to_text(entry) == "copy folder, lab folder"
       and outlog.copied_to_text(dict(entry, files=[str(res / "never.xlsx")])) == "")
    many = [str(res / "Export_x" / f"t{i:04d}.tif") for i in range(outlog.SENT_FILES_MAX + 50)]
    outlog.sent_path().unlink()
    outlog.record_sent("lab", {"pictures": len(many)}, res, lab_exp, many)
    e = outlog.sent_entries()[0]
    big = dict(when="2026-12-01T10:00:00", kind="export", name="dish 1.nd2",
               folder=str(res / "Export_x"), files=[many[-1]])
    ok("A a copy too big to list every file: the first 300 are kept, the rest is told "
       "from its folder, kind and time",
       len(e["files"]) == outlog.SENT_FILES_MAX and e.get("more") is True
       and outlog.copied_to(big) == ["lab"]
       and outlog.copied_to(dict(big, files=[many[0]])) == ["lab"]
       and outlog.copied_to(dict(big, kind="saved")) == []
       and outlog.copied_to(dict(big, when="2099-01-01T00:00:00")) == []
       and outlog.copied_to(dict(big, folder=str(OUT / "a" / "elsewhere"))) == [],
       (len(e["files"]), outlog.copied_to(big)))
    line = json.dumps(dict(when="2026-12-01T10:00:00", place="copy", kinds={"saves": 1},
                           n=1, source="s", dest="d", files=["f" * 200]))
    outlog.sent_path().write_text("\n".join([line] * 4000) + "\n", encoding="utf-8")
    outlog.record_sent("copy", {"saves": 1}, res, dst, [str(res / "last.npz")])
    left = outlog.sent_entries()
    ok("A the list stays short (the oldest lines go, the newest stays)",
       len(left) <= outlog.SENT_KEEP and left[0]["files"] == [str(res / "last.npz")]
       and outlog.sent_path().stat().st_size < 2 * outlog.SENT_BYTES, len(left))
    outlog.sent_path().write_text(keep, encoding="utf-8")

    # ---- the profile's back-up zip
    C.set_backup_root(None)
    C.set_profile_zip(None)
    ok("A back-up zip, lab folder connected: it goes to People/<me>/Backups",
       X.backup_places(on_close=True) == [pd / "Backups"] and not X.own_zip_on())
    back = OUT / "a" / "my backups"
    back.mkdir(parents=True)
    C.set_backup_root(back)
    own = back / C.BACKUP_DIR / "Profile"
    ok("A a back-up folder from before, never chosen here: as before - not used while "
       "the lab folder is connected",
       X.backup_places(on_close=True) == [pd / "Backups"] and C.profile_zip_choice() is None)
    C.set_profile_zip(True)
    ok("A ... ticked in the table: the zip goes to both places",
       X.backup_places(on_close=True) == [pd / "Backups", own] and X.own_zip_on())
    UP.set_server_option("backup_on_close", False)
    ok("A ... each place has its own switch",
       X.backup_places(on_close=True) == [own] and X.backup_places() == [pd / "Backups", own])
    UP.set_server_option("backup_on_close", True)
    X._close_backup()
    name = f"PeterPiper backup {me} {datetime.now():%Y-%m-%d}.zip"
    ok("A the back-up when PeterPiper closes writes the zip at each place",
       (pd / "Backups" / name).is_file() and (own / name).is_file()
       and (pd / "Backups" / name).stat().st_size == (own / name).stat().st_size)
    C.set_profile_zip(False)
    ok("A ... unticked: only the lab folder (the back-up folder itself is kept)",
       X.backup_places(on_close=True) == [pd / "Backups"] and C.backup_root() == str(back))
    L.unlink()
    C.set_profile_zip(None)
    ok("A no lab folder, a back-up folder from before: as before - the zip goes there "
       "when PeterPiper closes",
       X.backup_places(on_close=True) == [own] and X.backup_folder() == own)
    UP.set_server_option("backup_on_close", False)
    ok("A ... and not with 'when PeterPiper closes' off (as before)",
       X.backup_places(on_close=True) == [])
    UP.set_server_option("backup_on_close", True)
    L.connect(LAB, "Test User")
    C.set_backup_root(None)

    # ---- the same rules in plain words
    text = X.lab_summary()
    ok("A the lab folder's rules in plain words",
       text == "By itself: saves and autosaves, exports. Not: big pictures (TIFF), Compare "
               "results and graphs, the movies. Profile back-up on closing and once a day.",
       text)
    line, tips = X.where_line("exports")
    ok("A the export window's line: both places",
       line == "Also copied to: your copy folder, the lab folder"
       and tips == ["Your copy folder (Microscope copies): saves and autosaves, exports, big "
                    "pictures (TIFF), Compare results and graphs.",
                    "The lab folder (Test lab): saves and autosaves, exports."], (line, tips))
    UP.set_server_option("upload_exports", False)
    C.set_copy_rules(exports=False)
    ok("A ... exports unticked everywhere: 'Kept on this computer only'",
       X.where_line("exports")[0] == "Kept on this computer only")
    UP.set_server_option("upload_exports", True)
    C.set_copy_rules(exports=True)
    cen.shutdown(timeout=5.0)


# ==========================================================================
#  B) the window
# ==========================================================================
def fits(dlg, max_w=1100, max_h=680):
    """'' when nothing is cut off and the window is small enough for 1366 x 768."""
    from peterpiper.gui import storagedlg as SD
    bad = []
    if dlg.width() > max_w or dlg.height() > max_h:
        bad.append(f"window {dlg.width()} x {dlg.height()}")
    if dlg.findChildren(QAbstractScrollArea):
        bad.append("a scroll area")
    for c in dlg.findChildren(QWidget):
        if not c.isVisibleTo(dlg):
            continue
        p = c.parentWidget()
        g = c.geometry()
        if p is not None and (g.left() < -1 or g.top() < -1 or g.right() > p.width() + 1
                              or g.bottom() > p.height() + 1):
            bad.append(f"{type(c).__name__} '{getattr(c, 'text', lambda: '')()}' outside")
        if isinstance(c, (QLabel, QPushButton, QCheckBox)) and c.text():
            if isinstance(c, QLabel) and (c.wordWrap() or "<" in c.text()):
                continue
            if isinstance(c, SD._PlaceLabel):
                continue                       # (shortened on purpose: checked on their own)
            need = c.fontMetrics().horizontalAdvance(c.text().replace("&&", "&"))
            room = c.width() - (26 if isinstance(c, QCheckBox) else 0)
            if need > room + 2:
                bad.append(f"'{c.text()}' needs {need} px, has {room}")
    return "; ".join(bad)


def all_texts(w) -> str:
    out = []
    for c in [w] + w.findChildren(QWidget):
        for get in ("text", "title", "toolTip", "windowTitle"):
            fn = getattr(c, get, None)
            try:
                v = fn() if callable(fn) else ""
            except TypeError:
                v = ""
            if isinstance(v, str) and v:
                out.append(v)
    return "\n".join(out)


HIDDEN_WORDS = ("smart auto", "crown", "palette", "developer", "cheat", "logo")


def part_b():
    print("\n=== B) the window ===", flush=True)
    from peterpiper.gui import storagedlg as SD
    me = start_user()
    pd = connect_lab()

    # ---- nothing chosen, nothing connected
    L.unlink()
    C.set_copy_root(None)
    C.set_backup_root(None)
    C.set_profile_zip(None)
    C.set_results_root(None)
    d = SD.StorageDialog(None, [])
    d.show()
    pump(0.2)
    ok("B the table: three places as columns, five kinds of file as rows",
       [t for _k, t in SD.COLS] == ["This computer", "Your copy folder", "Lab folder"]
       and [t for _k, t in SD.ROWS] == ["Saves and autosaves", "Exports (Excel, Prism, tables)",
                                         "Big pictures in an export (TIFF)",
                                         "Compare results and graphs", "The movies (.nd2)"]
       and [d.row_name[k].text() for k, _t in SD.ROWS] == [t for _k, t in SD.ROWS]
       and [d.col_name[k].text() for k, _t in SD.COLS] == [t for _k, t in SD.COLS])
    ok("B 'This computer' has no boxes: 'always' (movies: 'stay where they are')",
       all(d.cell_word[("here", k)].text() == "always" for k in ("saves", "exports", "pictures",
                                                                 "compare"))
       and d.cell_word[("here", "movies")].text() == "stay where they are"
       and not [key for key in d.box if key[0] == "here"])
    ok("B movies and the copy folder: 'never' (no box)",
       d.cell_word[("copy", "movies")].text() == "never" and ("copy", "movies") not in d.box
       and ("lab", "movies") in d.box and len(d.box) == 9)
    ok("B nothing chosen: 'Next to each movie', 'None chosen' + 'Choose…', 'Not connected'",
       d.col_place["here"].full() == "Next to each movie"
       and d.col_place["copy"].full() == "None chosen"
       and d.col_link["copy"].plain() == "Choose…" and d.col_link["here"].plain() == "Change…"
       and d.col_place["lab"].full() == "Not connected" and "lab" not in d.col_link)
    ok("B a place that is not chosen: its boxes are greyed out and say what to do first",
       not any(c.isEnabled() for c in d.box.values())
       and all("Choose your copy folder first" in c.toolTip()
               for (p, _k), c in d.box.items() if p == "copy")
       and all("Connect the lab folder first" in c.toolTip() and "start window" in c.toolTip()
               for (p, _k), c in d.box.items() if p == "lab")
       and "Choose your copy folder first" in d.col_name["copy"].toolTip()
       and "Connect the lab folder first" in d.col_name["lab"].toolTip())
    ok("B the lab folder's hover text says where it is connected",
       "start window" in d.col_place["lab"].toolTip()
       and "Lab folder &amp; backup" in d.col_place["lab"].toolTip())
    was = d.ticks()
    for k, _t in SD.ROWS:
        d.row_name[k].click()
    d.col_name["copy"].click()
    ok("B clicking names changes nothing while no place is chosen", d.ticks() == was)
    ok("B the profile block without places: the switches wait, the facts are said",
       not d.chk_close.isEnabled() and not d.chk_daily.isEnabled()
       and not d.chk_zip.isEnabled() and not d.chk_zip.isChecked()
       and d.lbl_step.text() == "Kept in step with the lab folder: not connected"
       and d.lbl_other.full() == "Keep in step with your other computer: off"
       and "user window" in d.lbl_other.toolTip(), d.lbl_step.text())
    ok("B nothing found on this computer: the Choose… link says what to install",
       SD.NONE_FOUND in d.col_link["copy"].toolTip()
       and SD.NONE_FOUND in d.col_link["here"].toolTip())
    bad = fits(d)
    ok("B nothing chosen: fits a 1366 x 768 screen, no scroll bars, nothing cut off",
       not bad, bad or f"{d.width()} x {d.height()}")
    d.grab().save(str(SHOTS / "v45_where_empty.png"))

    # ---- choosing the copy folder switches its column on
    picked = []
    d._pick = lambda button, for_results, extra=None: (picked.append((for_results, extra)),
                                                       str(DRIVE))[1]
    d.col_link["copy"].click()
    ok("B a copy folder chosen: shown, the link reads 'Change…', its boxes can be ticked",
       d.copy_folder() == str(DRIVE) and d.col_link["copy"].plain() == "Change…"
       and all(c.isEnabled() and c.isChecked() for (p, _k), c in d.box.items() if p == "copy")
       and not any(c.isEnabled() for (p, _k), c in d.box.items() if p == "lab")
       and d.chk_zip.isEnabled() and picked == [(True, None)], picked)
    ok("B ... nothing is stored before Save", C.copy_root() == "")
    d.reject()
    ok("B Cancel: nothing changed", C.copy_root() == "" and d.result() == 0)

    # ---- both places there
    L.connect(LAB, "Test User")
    C.set_copy_root(DRIVE)
    told = []
    SD.NOTIFY.changed.connect(lambda: told.append(1))
    d = SD.StorageDialog(None, [])
    d.show()
    pump(0.2)
    ok("B both places there: 'Connected: Test lab', every box can be ticked",
       d.col_place["lab"].full() == "Connected: Test lab"
       and all(c.isEnabled() for c in d.box.values())
       and d.col_place["copy"].full() == str(DRIVE)
       and str(DRIVE) in d.col_place["copy"].toolTip())
    ok("B the boxes show the rules as they are (nothing changed for an earlier user)",
       d.ticks() == {"copy": {"saves": True, "exports": True, "pictures": True,
                              "compare": True},
                     "lab": {"saves": True, "exports": True, "pictures": False,
                             "compare": False, "movies": False}}, d.ticks())
    ok("B short places are shown whole",
       all(d.col_place[k].text() == d.col_place[k].full() for k in ("here", "lab")))
    bad = fits(d)
    ok("B both places: fits a 1366 x 768 screen, no scroll bars, nothing cut off",
       not bad, bad or f"{d.width()} x {d.height()}")
    d.grab().save(str(SHOTS / "v45_where_table.png"))
    no_tip = [f"{type(c).__name__} '{c.text()}'" for c in d.findChildren(QWidget)
              if isinstance(c, (QCheckBox, QPushButton, SD._Link)) and not c.toolTip()]
    ok("B every tick box, button and link has a hover text", not no_tip, no_tip)
    ok("B the names' hover texts say what a click does",
       all("Click: tick every place in this row" in d.row_name[k].toolTip()
           for k, _t in SD.ROWS)
       and all("Click: tick every kind of file for this place" in d.col_name[k].toolTip()
               for k in ("copy", "lab"))
       and SD.ROW_HINT in all_texts(d))
    d.row_name["pictures"].click()
    ok("B a row's name ticks every box of the row",
       d.box[("copy", "pictures")].isChecked() and d.box[("lab", "pictures")].isChecked())
    d.row_name["pictures"].click()
    ok("B ... and unticks them all when all were ticked",
       not d.box[("copy", "pictures")].isChecked() and not d.box[("lab", "pictures")].isChecked())
    d.col_name["lab"].click()
    ok("B a column's name ticks every box of the column",
       all(c.isChecked() for (p, _k), c in d.box.items() if p == "lab")
       and not d.box[("copy", "pictures")].isChecked())
    d.col_name["lab"].click()
    ok("B ... and unticks them all when all were ticked",
       not any(c.isChecked() for (p, _k), c in d.box.items() if p == "lab"))
    d.row_name["movies"].click()
    ok("B the movies' row has one box: the lab folder's",
       d.box[("lab", "movies")].isChecked())
    d.row_name["movies"].click()
    d.box[("lab", "saves")].setChecked(True)
    d.box[("lab", "compare")].setChecked(True)
    d.box[("copy", "pictures")].setChecked(False)
    d.chk_daily.setChecked(False)
    d._save()
    ok("B Save stores each rule with its place's other settings",
       d.result() == 1
       and C.copy_rules() == {"saves": True, "exports": True, "pictures": False,
                              "compare": True}
       and X.lab_rules() == {"saves": True, "exports": False, "pictures": False,
                             "compare": True, "movies": False}
       and UP.server_option("backup_daily") is False
       and UP.server_option("backup_on_close") is True, (C.copy_rules(), X.lab_rules()))
    ok("B ... and tells the other windows", told == [1], told)
    ok("B ... what was not touched stays as it was (no back-up folder, never chosen)",
       C.backup_root() == "" and C.profile_zip_choice() is None and C.copy_root() == str(DRIVE))
    d = SD.StorageDialog(None, [])
    ok("B opened again: shown as saved",
       d.ticks() == {"copy": {"saves": True, "exports": True, "pictures": False,
                              "compare": True},
                     "lab": {"saves": True, "exports": False, "pictures": False,
                             "compare": True, "movies": False}}
       and not d.chk_daily.isChecked() and d.chk_close.isChecked())

    # ---- the profile block
    ok("B the profile: kept in step with the lab folder - a fact, no switch",
       d.lbl_step.text() == "Kept in step with the lab folder: always while connected"
       and "no switch" in d.lbl_step.toolTip())
    ok("B the back-up zip to the copy folder: off at first, can be ticked",
       d.chk_zip.text() == "Back-up zip to your copy folder when PeterPiper closes"
       and d.chk_zip.isEnabled() and not d.chk_zip.isChecked() and not d.link_zip.isVisibleTo(d))
    d.chk_zip.setChecked(True)
    d.chk_daily.setChecked(True)
    d._save()
    ok("B ticked: the copy folder becomes the back-up folder (none was set)",
       C.backup_root() == str(DRIVE) and C.profile_zip_choice() is True
       and X.backup_places(on_close=True) == [pd / "Backups",
                                              DRIVE / C.BACKUP_DIR / "Profile"])
    back = OUT / "b" / "Old backups"
    back.mkdir(parents=True)
    C.set_backup_root(back)
    from peterpiper import profilesync
    other = OUT / "b" / "My other computer"
    other.mkdir(parents=True)
    profilesync.set_folder("Test User", other, sync_now=False)
    d = SD.StorageDialog(None, [])
    d.show()
    pump(0.2)
    ok("B another back-up folder from before is kept and shown, with 'Change…'",
       d.chk_zip.text() == "Back-up zip to your back-up folder when PeterPiper closes"
       and d.chk_zip.isChecked() and d.lbl_zip_folder.full() == "Old backups"
       and str(back) in d.lbl_zip_folder.toolTip() and d.link_zip.isVisibleTo(d)
       and d.backup_folder() == str(back))
    ok("B 'Keep in step with your other computer': said, with where it is set",
       d.lbl_other.full() == "Keep in step with your other computer: on (My other computer)"
       and "user window" in d.lbl_other.toolTip() and "Keep in step" in d.lbl_other.toolTip(),
       d.lbl_other.full())
    ok("B the muted line: made by themselves, in the background, nothing deleted",
       "right after each save and export, in the background" in SD.HOW
       and "never deletes anything at a place" in SD.HOW and SD.HOW in all_texts(d))
    outlog.sent_path().unlink(missing_ok=True)
    outlog.record_sent("lab", {"exports": 3}, OUT / "a" / "data", pd / "Exports", ["x"])
    opened = []
    d._open_saved = lambda: opened.append(1)
    ok("B 'Last sent' and the button 'Show what was sent'",
       d.btn_sent.text() == "Show what was sent"
       and d.lbl_sent.full().startswith("Last sent: "))
    d.btn_sent.click()
    ok("B ... the button opens Saved files; the line is read again",
       opened == [1]
       and d.lbl_sent.full() == "Last sent: 3 export files to the lab folder, just now",
       d.lbl_sent.full())
    bad = fits(d)
    ok("B with a back-up folder and a long line: still fits, nothing cut off",
       not bad, bad or f"{d.width()} x {d.height()}")
    short = [w.full() for w in (d.lbl_other, d.lbl_zip_folder, d.lbl_sent, d.col_place["lab"])
             if w.text() != w.full()]
    ok("B ... the lines of the profile block and 'Last sent' are shown whole",
       not short, short)
    d.grab().save(str(SHOTS / "v45_where_profile.png"))
    d.chk_zip.setChecked(False)
    d._save()
    ok("B unticked: no zip there any more; the back-up folder itself is kept",
       C.profile_zip_choice() is False and C.backup_root() == str(back)
       and X.backup_places(on_close=True) == [pd / "Backups"])
    d = SD.StorageDialog(None, [])
    d._menu_choice = lambda button, extra=None: "none"
    d._choose_backup()
    d._save()
    ok("B 'No backup folder' in its menu clears it", C.backup_root() == "")
    profilesync.turn_off("Test User")

    # ---- the results folder and the copy folder must differ
    d = SD.StorageDialog(None, [])
    d.set_results_folder(str(DRIVE))
    n = len(BOXES)
    d._save()
    ok("B the copy folder cannot be the folder the results go to",
       len(BOXES) > n and "different" in str(BOXES[-1]) and C.results_root() == ""
       and d.result() == 0)
    d._menu_choice = lambda button, extra=None: "next"
    d._choose_results()
    ok("B 'Next to each movie' in the menu puts the results back", d.results_folder() == "")
    d._menu_choice = lambda button, extra=None: "none"
    d._choose_copy()
    ok("B 'No copy folder' in the menu: the column is greyed out again",
       d.copy_folder() == "" and not d.box[("copy", "saves")].isEnabled()
       and d.col_link["copy"].plain() == "Choose…")
    d.reject()

    # ---- the daylight theme, and no hidden extra is named
    TH.apply(APP, "daylight", max(10.0, W.base_font_pt() + 1.0))
    d = SD.StorageDialog(None, [])
    d.show()
    pump(0.2)
    bad = fits(d)
    ok("B the light theme: fits too", not bad, bad)
    TH.apply(APP, "midnight", max(10.0, W.base_font_pt() + 1.0))
    text = all_texts(d).lower()
    ok("B no hidden extra is named anywhere in the window",
       not [w for w in HIDDEN_WORDS if w in text], [w for w in HIDDEN_WORDS if w in text])
    d.reject()
    C.set_copy_rules(saves=True, exports=True, pictures=True, compare=True)
    for k, v in (("upload_saves", True), ("upload_exports", True), ("upload_pictures", False),
                 ("upload_compare", False), ("upload_movies", False)):
        UP.set_server_option(k, v)
    C.set_profile_zip(None)


# ==========================================================================
#  C) the other windows
# ==========================================================================
def part_c():
    print("\n=== C) the other windows ===", flush=True)
    from peterpiper.gui import exportdlg as ED
    from peterpiper.gui import outlogdlg as OD
    from peterpiper.gui import serverpanel as SP
    from peterpiper.gui import storagedlg as SD
    me = start_user()
    pd = connect_lab()
    C.set_copy_root(DRIVE) if not DRIVE.is_dir() or C.copy_root() != str(DRIVE) else None
    DRIVE.mkdir(parents=True, exist_ok=True)
    C.set_copy_root(DRIVE)

    # ---- the Lab tab
    p = SP.ServerPanel(None, check=False)
    p.resize(580, 520)
    p.show()
    pump(0.2)
    ok("C the Lab tab says in plain words what goes to the lab folder by itself",
       p.lbl_goes.text() == X.lab_summary()
       and p.lbl_goes.text().startswith("By itself: saves and autosaves, exports. Not: big "
                                        "pictures (TIFF)"),
       p.lbl_goes.text())
    ok("C ... the five tick boxes are gone from the tab (one place to set them)",
       sorted(p.chk) == ["prefetch"]
       and not [c.text() for c in p.findChildren(QCheckBox)
                if c.text() in ("Saves and autosaves", "Exports", "Back up once a day",
                                "Back up when PeterPiper closes")
                or c.text().startswith("Analysed movies")])
    ok("C ... its hover text lists every place",
       "Your copy folder (Microscope copies)" in p.lbl_goes.toolTip()
       and "The lab folder (Test lab)" in p.lbl_goes.toolTip())
    ok("C the button 'What goes where…' with a hover text",
       p.btn_where.text() == "What goes where…" and "One table" in p.btn_where.toolTip())
    ok("C the tab's two boxes: what goes there, and the movies that come from there",
       [b.title() for b in p.findChildren(QGroupBox)] == ["What goes to the lab folder",
                                                          "Movies from the lab folder"],
       [b.title() for b in p.findChildren(QGroupBox)])
    heard = []
    p.changed.connect(lambda: heard.append(1))

    def table_saved():
        UP.set_server_option("upload_exports", False)
        UP.set_server_option("upload_movies", True)
        UP.set_server_option("backup_daily", False)
        return True
    opened = []
    p._open_table = lambda: (opened.append(1), table_saved())[1]
    p.btn_where.click()
    ok("C ... it opens the table; the summary follows what was saved there",
       opened == [1] and heard
       and p.lbl_goes.text() == "By itself: saves and autosaves, the movies. Not: exports, "
                                "big pictures (TIFF), Compare results and graphs. Profile "
                                "back-up on closing.", p.lbl_goes.text())
    UP.set_server_option("upload_exports", True)
    UP.set_server_option("upload_movies", False)
    UP.set_server_option("backup_daily", True)
    SD.NOTIFY.changed.emit()
    ok("C ... also when the table is saved from another window",
       p.lbl_goes.text() == X.lab_summary() and "exports. Not:" in p.lbl_goes.text())
    p._show_sizes(12_000_000_000)
    ok("C the size of the movies still in the queue is said on hover",
       "Movies still to do in your queue" in p.lbl_goes.toolTip())
    ok("C the connection part of the tab is as it was",
       p.btn_connect.text() == "Change..." and "Test lab" in p.lbl_folder.full()
       and p.btn_setup.text() == "Set up a lab folder..." and p.btn_backup.isEnabled()
       and p.chk["prefetch"].isChecked() and "<img" in p.chk["prefetch"].toolTip())
    p.grab().save(str(SHOTS / "v45_where_lab_tab.png"))
    L.unlink()
    p.refresh()
    ok("C not connected: the tab says nothing goes there, and what will",
       p.lbl_goes.text() == "Not connected: nothing is sent. Once it is: saves and "
                            "autosaves, exports; profile back-up on closing and once a day.",
       p.lbl_goes.text())
    L.connect(LAB, "Test User")
    p.refresh()
    text = all_texts(p).lower()
    ok("C no hidden extra is named on the tab",
       not [w for w in HIDDEN_WORDS if w in text], [w for w in HIDDEN_WORDS if w in text])
    p.close()
    p.deleteLater()
    pump(0.1)

    # ---- Saved files: 'Also copied to'
    try:
        outlog.log_path().unlink()
    except OSError:
        pass
    outlog.sent_path().unlink(missing_ok=True)
    res = OUT / "c" / "data" / "OUTPUT_dish 3" / me
    f_exp = [str(write(res / "Export_2026-12-02_09-00-00" / "dish 3_nucleus.xlsx", b"x"))]
    f_save = [str(write(res / "dish 3_ROIs.npz", b"s"))]
    f_graph = [str(write(res / "Graphs" / "dish 3_graph.png", b"g"))]
    f_cmp = [str(write(res / "Comparisons" / "Compare_x.prism", b"c"))]
    outlog.record("compare", "Compare_x", f_cmp, "A comparison")
    outlog.record("graph", "dish 3.nd2", f_graph, "Save graph")
    outlog.record("saved", "dish 3.nd2", f_save, "SAVE")
    outlog.record("export", "dish 3.nd2", f_exp, "Export of dish 3.nd2")
    outlog.record_sent("copy", {"exports": 1}, res, DRIVE / "OUTPUT_dish 3" / me, f_exp)
    outlog.record_sent("lab", {"exports": 1}, res, pd / "Exports", f_exp)
    outlog.record_sent("copy", {"saves": 1}, res, DRIVE / "OUTPUT_dish 3" / me, f_save)
    outlog.record_sent("lab", {"compare": 1}, res, pd / "Exports", f_graph)
    from peterpiper import history as H
    real_index = H._load_index
    H._load_index = lambda *a, **k: {}
    opened = []
    OD._open = lambda path: opened.append(path)
    d = OD.OutputsDialog()
    d.show()
    pump(0.2)
    d.resize(1200, 700)
    pump(0.2)
    heads = [d.table.horizontalHeaderItem(i).text() for i in range(d.table.columnCount())]
    by_what = {d.table.item(r, 1).text(): d.table.item(r, OD.COL_COPIED).text()
               for r in range(d.table.rowCount())}
    ok("C Saved files has the column 'Also copied to'",
       heads == ["When", "What", "Name", "Files", "Also copied to", "Folder"]
       and d.table.horizontalHeaderItem(OD.COL_COPIED).toolTip() == OD.COPIED_TIP, heads)
    ok("C ... 'copy folder', 'lab folder', both - or empty",
       by_what == {"Export": "copy folder, lab folder", "SAVE": "copy folder",
                   "Graph": "lab folder", "Compare / average": ""}, by_what)
    ok("C ... the folder of each save is still shown and opens",
       d.table.item(0, OD.COL_FOLDER).text() and d.btn_folder.isEnabled())
    ok("C ... the table still has no sideways scroll bar; the new column shows its words whole",
       not d.table.horizontalScrollBar().isVisible()
       and d.table.columnWidth(OD.COL_COPIED)
       >= d.table.fontMetrics().horizontalAdvance("copy folder, lab folder"),
       [d.table.columnWidth(i) for i in range(d.table.columnCount())])
    d._open_folder()
    ok("C ... Open folder opens the picked save's folder",
       opened and Path(opened[-1]).is_dir(), opened[-1:])
    d.ed.setText("lab folder")
    ok("C ... typing a place in the filter keeps the saves copied there",
       d.table.rowCount() == 2 and {d.table.item(r, 1).text()
                                    for r in range(d.table.rowCount())} == {"Export", "Graph"})
    d.ed.setText("")
    pump(0.2)
    d.grab().save(str(SHOTS / "v45_where_saved_files.png"))
    d.close()
    H._load_index = real_index

    # ---- the export window's one line
    cat = [dict(key="nucleus|excel", group="Nucleus", section="Data",
                label="Excel workbook (every cell's values)"),
           dict(key="*|methods", group="Whole experiment", section="", label="Methods")]
    e = ED.ExportDialog(cat, ["nucleus|excel"], ["nucleus|excel"], "Test / Export", None,
                        prefix="dish 3", folder=str(res), usual=str(res))
    e.show()
    pump(0.2)
    ok("C the export window: one quiet line - 'Also copied to: ...' with 'Change…'",
       e.where_text == "Also copied to: your copy folder, the lab folder"
       and e.where_text in e.lbl_where.text() and "Change…</a>" in e.lbl_where.text()
       and e.lbl_where.property("muted") is True and e.lbl_where.isVisibleTo(e),
       e.lbl_where.text())
    ok("C ... its hover text lists which kinds go where",
       "Your copy folder (Microscope copies): saves and autosaves, exports"
       in e.lbl_where.toolTip() and "The lab folder (Test lab): saves and autosaves, exports"
       in e.lbl_where.toolTip())

    def unticked():
        UP.set_server_option("upload_exports", False)
        C.set_copy_rules(exports=False)
        return True
    opened = []
    e._open_where = lambda: (opened.append(1), unticked())[1]
    e.lbl_where.linkActivated.emit("where")
    ok("C ... 'Change…' opens the table; afterwards 'Kept on this computer only'",
       opened == [1] and e.where_text == "Kept on this computer only"
       and "Kept on this computer only" in e.lbl_where.text(), e.lbl_where.text())
    ok("C ... the export window still fits and keeps its list",
       e.width() <= 1100 and e.height() <= 680 and e.keys() == ["nucleus|excel"]
       and e.chk_remember.isChecked())
    UP.set_server_option("upload_exports", True)
    C.set_copy_rules(exports=True)
    e._show_where()
    pump(0.1)
    e.grab().save(str(SHOTS / "v45_where_export_line.png"))
    e.close()

    # ---- the analysis window: the second copy is on the list; 'Save this graph'
    from peterpiper.gui import clickwin as CW
    outlog.sent_path().unlink(missing_ok=True)
    nd2, res2 = make_results(OUT / "c" / "data", "dish 4")
    t = CW.keep_copy_task(str(nd2), str(res2))
    ok("C the analysis window's second copy is a background task", t is not None)
    if t is not None:
        t.wait(30)
        pump(0.3)
    sent = outlog.sent_entries()
    dst = DRIVE / "OUTPUT_dish 4" / me
    ok("C ... and what it copied is on the list of what was sent, by kind",
       t is not None and t.state == T.DONE and len(sent) == 1 and sent[0]["place"] == "copy"
       and sent[0]["kinds"] == {"saves": 2, "exports": 2, "pictures": 1, "compare": 2}
       and Path(sent[0]["source"]) == res2 and Path(sent[0]["dest"]) == dst,
       sent[:1])
    C.set_copy_rules(saves=False, exports=False, pictures=False, compare=False)
    ok("C ... with every kind unticked no copy is started",
       CW.keep_copy_task(str(nd2), str(res2)) is None)
    C.set_copy_rules(saves=True, exports=True, pictures=True, compare=True)
    calls = []
    real_after = X.after_written
    X.after_written = lambda files, kind="compare", **k: calls.append((list(files), kind)) or []
    graph = write(res2 / "Graphs" / "dish 4_ratio.png", b"graph")
    fake = SimpleNamespace(_busy=lambda on: None, exp=SimpleNamespace(nd2_path=str(nd2)),
                           progress=SimpleNamespace(reset=lambda m: None),
                           _notify=lambda *a: None, set_status=lambda s: None,
                           _update_next=lambda: None)
    CW.ClickWindow._on_graph_saved(fake, [str(graph)])
    X.after_written = real_after
    ok("C 'Save this graph' makes the one call with the files it wrote",
       calls == [([str(graph)], "compare")], calls)
    ok("C ... and the graph is in the saved-files log as before",
       outlog.entries()[0]["kind"] == "graph" and outlog.entries()[0]["files"] == [str(graph)])

    # ---- Compare: every save is followed by the same one call
    import re
    from peterpiper.gui import comparewin as CMP
    calls = []
    real_after = X.after_written
    X.after_written = lambda files, kind="compare", **k: calls.append((list(files), kind)) or []
    CMP._also_copy([Path("a.prism"), "b.csv"])
    CMP._also_copy(None)
    ok("C Compare hands what it wrote to the same call (paths as text, kind 'compare')",
       calls == [(["a.prism", "b.csv"], "compare"), ([], "compare")], calls)

    def boom(*a, **k):
        raise OSError("the drive is gone")
    X.after_written = boom
    try:
        CMP._also_copy(["a.prism"])
        calm = True
    except Exception:                                              # noqa: BLE001
        calm = False
    X.after_written = real_after
    ok("C ... a copy that fails can never stop a Compare save", calm)
    src = Path(CMP.__file__).read_text(encoding="utf-8").splitlines()
    saves = [i for i, ln in enumerate(src)
             if re.match(r'\s+outlog\.record\("compare", ', ln)]
    ok("C ... and each of Compare's saves is followed by it",
       len(saves) == 4 and all(src[i + 1].strip() == "_also_copy(files)" for i in saves),
       str(saves))
    T.center().shutdown(timeout=5.0)


def main() -> int:
    for name, part in (("A", part_a), ("B", part_b), ("C", part_c)):
        if name not in PARTS:
            continue
        try:
            part()
        except Exception as exc:                                   # noqa: BLE001
            import traceback
            traceback.print_exc()
            ok(f"{name} ran without an error", False, repr(exc))
    good = sum(1 for _n, c in RESULTS if c)
    print(f"\n{good} / {len(RESULTS)} checks passed")
    for n, c in RESULTS:
        if not c:
            print("  FAILED:", n)
    return 0 if good == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
