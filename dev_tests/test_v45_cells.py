"""
Developer test (not shipped): PeterPiper 4.5 - the cell list beside the graph can be put
in order, shows the best cells in green, and can exclude every cell below one.

    MPLBACKEND=Agg QT_QPA_PLATFORM=offscreen python dev_tests/test_v45_cells.py

Made-up numbers only (8 cells, GFP and Cy5, background 100 counts) - no lab data.
PETERPIPER_HOME is a fresh folder under _out.

A) THE ORDER   a click on a column's title puts the whole list in order, a second click
               the other way round; the start is 'x bg', the brightest first. With two
               channels a cell counts by its weaker one. The list follows the quantity
               shown and the baseline. Only the ROWS move: cell numbers, colours, texts,
               the graph's numbers and the selection stay with their cell.
B) GREEN       the brightest third of the cells that are not 'low' is written in the
               theme's 'ok' colour (not bold); 'low' stays the warning colour, bold.
C) BELOW       right-click a cell: 'Exclude all cells below this (n)' asks the window
               for every included cell under that row, in one step (one Undo).
D) THE WINDOW  the order you chose is remembered in the settings; a ticked row does not
               jump; nothing is cut off; 400 cells are put in order quickly.
"""
from __future__ import annotations

import os
import shutil
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
OUT = REPO / "_out" / "v45_cells"
SHOTS = REPO / "_out" / "shots"
shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir(parents=True)
SHOTS.mkdir(parents=True, exist_ok=True)
os.environ["PETERPIPER_HOME"] = str(OUT / "home")
os.environ["PETERPIPER_RESULTS"] = str(OUT / "PeterPiper results")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLBACKEND", "Agg")
os.environ.setdefault("MPLCONFIGDIR", str(OUT / "home" / "mpl"))
sys.path.insert(0, str(REPO / "app"))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:                                                  # noqa: BLE001
    pass

from PySide6.QtCore import QPoint, Qt                               # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox            # noqa: E402

APP = QApplication(sys.argv)
for _n in ("information", "warning", "critical"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Ok))

from peterpiper.config import Experiment, Settings, load_settings   # noqa: E402
from peterpiper.gui import theme as TH                              # noqa: E402
from peterpiper.gui import traces as TR                             # noqa: E402
from peterpiper.gui.traces import COL_NOTE, COL_XBG, TracePanel     # noqa: E402
from peterpiper.measure import Measurements                         # noqa: E402

N = [0]
FAILS = []


def ok(name, cond, extra=""):
    if cond:
        N[0] += 1
    else:
        FAILS.append(name)
    print(("PASS " if cond else "FAIL ") + name
          + ("" if isinstance(extra, str) and extra == "" else f"  [{extra}]"), flush=True)


def pump(sec=0.2):
    t = time.time()
    while time.time() - t < sec:
        APP.processEvents()
        time.sleep(0.01)


CH = ["GFP", "Cy5"]
BG = 100.0
GFP = (20.0, 93.0, 47.0, 25.0, 1.2, 7.2, 3.0, 10.0)        # x background at the baseline
CY5 = (5.0, 50.0, 40.0, 36.0, 11.0, 18.0, 13.0, 13.0)
T = 5


def made_up(gfp=GFP, cy5=CY5) -> Measurements:
    n = len(gfp)
    mean = np.zeros((T, 2, n))
    for t in range(T):
        mean[t, 0] = np.array(gfp) * BG * (1.0 + 0.1 * t)
        mean[t, 1] = np.array(cy5) * BG
    mean[2, 0, 5] = 200.0 * BG                    # at timepoint 3 cell 6 is the brightest
    return Measurements(mean=mean, background=np.full((T, 2), BG), area_px=np.full((T, n), 50.0),
                        n_saturated=np.zeros((T, 2, n), int), quality=np.ones((T, n)),
                        channels=list(CH), roi_mode="nucleus")


def exp() -> Experiment:
    e = Experiment(nd2_path=str(OUT / "made_up.nd2"), out_dir=str(OUT / "results"),
                   channels=list(CH), n_timepoints=T, width=128, height=96, um_per_px=0.5,
                   seconds_per_frame=30.0)
    e.export_tiffs = False
    return e


def panel(M=None, sort=None, n=8, inc=None, why=None) -> TracePanel:
    tp = TracePanel(exp())
    if sort is not None:
        tp.set_sort(sort)
    tp.resize(560, 700)
    cells = list(range(n))
    tp.set_data(M if M is not None else made_up(), cells,
                [k for k in cells if k != 6] if inc is None else inc,
                {6: "excluded by you"} if why is None else why, "Nucleus", 0, 0,
                prefer=["F/F0 - GFP"])
    tp.show()
    pump()
    return tp


def shown(tp) -> list:
    """The cells row by row, read from the table itself."""
    return [int(tp.table.item(r, 0).data(Qt.UserRole)) for r in range(tp.table.rowCount())]


def heads(tp) -> list:
    return [tp.table.horizontalHeaderItem(c).text() for c in range(tp.table.columnCount())]


def click_head(tp, col) -> None:
    tp.table.horizontalHeader().sectionClicked.emit(col)
    pump(0.05)


# ======================================================================= A
def part_a():
    print("\n--- A) the order")
    ok("A the setting starts as 'xbg' (the brightest over background first)",
       Settings().ui_cell_sort == "xbg" and TR.SORT_DEFAULT == "xbg")
    ok("A how the order is remembered: 'xbg', 'cell-'; anything else = the start",
       TR.sort_text("xbg", False) == "xbg" and TR.sort_text("cell", True) == "cell-"
       and TR.sort_parts("cell-") == ("cell", True) and TR.sort_parts("note") == ("note", False)
       and TR.sort_parts("nonsense") == ("xbg", False) and TR.sort_parts(None) == ("xbg", False))
    plain = panel(sort="cell")
    ok("A 'cell' order: the rows are the cells 1 to 8, the title reads 'Cell ▲'",
       shown(plain) == list(range(8)) and heads(plain) == ["Include", "Cell ▲", "x bg", "Note"],
       (shown(plain), heads(plain)))
    tp = panel()
    said = []
    tp.sort_changed.connect(said.append)
    ok("A at the start the list is in x bg order, the brightest first ('x bg ▼')",
       shown(tp) == [1, 2, 3, 0, 7, 5, 6, 4] and heads(tp) == ["Include", "Cell", "x bg ▼", "Note"],
       (shown(tp), heads(tp)))
    ok("A ... each row is still its own cell: name, swatch, tick, note, x bg text",
       [tp.table.item(r, 1).text() for r in range(8)] == [f"Cell {k + 1}" for k in shown(tp)]
       and [tp.table.item(r, COL_XBG).text() for r in range(3)] == ["GFP 93x", "GFP 47x", "GFP 25x"]
       and tp.table.item(tp.row_of(6), 0).checkState() == Qt.Unchecked
       and tp.table.item(tp.row_of(6), COL_NOTE).text() == "excluded by you"
       and all(tp.table.item(r, 0).checkState() == Qt.Checked for r in range(8)
               if r != tp.row_of(6))
       and all(not tp.table.item(r, 1).icon().isNull() for r in range(8)))
    ok("A ... nothing but the rows differs from the 'cell' order: texts, flags, graph numbers",
       tp.flag_texts() == plain.flag_texts() and tp.low_cells() == plain.low_cells() == [4]
       and np.array_equal(tp._full, plain._full, equal_nan=True)
       and all(np.array_equal(a, b, equal_nan=True) if isinstance(a, np.ndarray) else a == b
               for a, b in zip(tp.current_series(), plain.current_series())))
    click_head(tp, COL_XBG)
    ok("A a second click on 'x bg': the dimmest first ('x bg ▲'), and the window is told",
       shown(tp) == [4, 6, 5, 7, 0, 3, 2, 1] and heads(tp)[COL_XBG] == "x bg ▲"
       and said == ["xbg-"], (shown(tp), heads(tp), said))
    click_head(tp, 1)
    a = shown(tp)
    click_head(tp, 1)
    ok("A 'Cell': by cell number, then the last cell first",
       a == list(range(8)) and shown(tp) == list(range(7, -1, -1))
       and heads(tp) == ["Include", "Cell ▼", "x bg", "Note"] and said[-2:] == ["cell", "cell-"],
       (a, shown(tp), said))
    click_head(tp, 0)
    a = shown(tp)
    click_head(tp, 0)
    ok("A 'Include': the included cells first, then the excluded ones first",
       a == [0, 1, 2, 3, 4, 5, 7, 6] and shown(tp) == [6, 0, 1, 2, 3, 4, 5, 7]
       and heads(tp)[0] == "Include ▲", (a, shown(tp), heads(tp)))
    click_head(tp, COL_NOTE)
    ok("A 'Note': the cells with a note first", shown(tp)[0] == 6 and
       shown(tp)[1:] == [0, 1, 2, 3, 4, 5, 7] and heads(tp)[COL_NOTE] == "Note ▲", shown(tp))
    tips = [tp.table.horizontalHeaderItem(c).toolTip() for c in range(4)]
    ok("A every title says in its hover what a click does (x bg: also what x bg is)",
       all("Click to put the list in order" in x for x in tips)
       and "how many times brighter" in tips[COL_XBG] and "weaker one" in tips[COL_XBG]
       and "in this order now" in tips[COL_NOTE] and "in this order now" not in tips[0],
       [x[-80:] for x in tips])
    # the list follows the quantity shown and the baseline
    click_head(tp, COL_XBG)
    tp.cmb_what.setCurrentText("R/R0 - GFP/Cy5")
    pump()
    ok("A a ratio: a cell counts by its WEAKER channel (GFP 20x · Cy5 5.0x counts as 5)",
       shown(tp) == [1, 2, 3, 7, 5, 0, 6, 4]
       and tp.table.item(0, COL_XBG).text() == "GFP 93x · Cy5 50x", shown(tp))
    tp.cmb_what.setCurrentText("F/F0 - Cy5")
    pump()
    ok("A the list follows the quantity shown (F/F0 Cy5: by Cy5; equal cells by number)",
       shown(tp) == [1, 2, 3, 5, 6, 7, 4, 0], shown(tp))
    tp.cmb_what.setCurrentText("F/F0 - GFP")
    tp.set_baseline(2)
    pump()
    ok("A ... and the baseline (at timepoint 3 cell 6 is the brightest)", shown(tp)[0] == 5,
       shown(tp))
    tp.set_baseline(0)
    pump()
    # the selection stays with its cell
    picked = []
    tp.cell_selected.connect(picked.append)
    tp.select(3)
    sel = [i.row() for i in tp.table.selectionModel().selectedRows()]
    click_head(tp, 1)
    sel2 = [i.row() for i in tp.table.selectionModel().selectedRows()]
    ok("A the marked row stays with its cell when the order changes",
       sel == [2] and sel2 == [3] and tp.row_of(3) == 3 and not picked, (sel, sel2, picked))
    click_head(tp, COL_XBG)
    tp.table.selectRow(0)
    pump(0.05)
    ok("A a click on a row finds THAT row's cell (row 1 = cell 2, the brightest)",
       picked == [1], str(picked))
    asked = []
    tp.include_set.connect(lambda k, on: asked.append((k, on)))
    tp.table.item(1, 0).setCheckState(Qt.Unchecked)
    pump(0.1)
    ok("A a tick in a row includes / excludes THAT row's cell (row 2 = cell 3)",
       asked == [(2, False)], str(asked))
    plain.close()
    return tp


# ======================================================================= B
def part_b(tp):
    print("\n--- B) the best cells in green")
    TH.apply(APP, "midnight", 10.0)
    tp._fill_table()
    pump()
    good, warn = TH.current().ok.lower(), TH.current().warn.lower()

    def look(k):
        it = tp.table.item(tp.row_of(k), COL_XBG)
        col = it.data(Qt.ForegroundRole)
        return (None if col is None else it.foreground().color().name().lower(), it.font().bold())
    ok("B the brightest third of the cells that are not low: cells 2 and 3 (7 not low -> 2)",
       tp.best_cells() == [1, 2], str(tp.best_cells()))
    ok("B ... are written in the theme's 'ok' green, not bold",
       look(1) == (good, False) and look(2) == (good, False), (look(1), look(2), good))
    ok("B ... 'low' stays the warning colour and bold; every other cell the normal text",
       look(4) == (warn, True) and all(look(k) == (None, False) for k in (0, 3, 5, 6, 7)),
       [look(k) for k in range(8)])
    tip_best = tp.table.item(tp.row_of(1), COL_XBG).toolTip()
    tip_other = tp.table.item(tp.row_of(0), COL_XBG).toolTip()
    ok("B ... the hover says why it is green, and that you decide",
       "One of the brightest" in tip_best and "you decide" in tip_best
       and "One of the brightest" not in tip_other)
    ok("B the green does not depend on the order or on your ticks",
       (tp.set_sort("cell"), tp.set_included([0, 3], {}), tp.best_cells())[-1] == [1, 2]
       and look(1) == (good, False))
    tp.set_included([k for k in range(8) if k != 6], {6: "excluded by you"})
    tp.set_sort("xbg")
    tp.set_low_bg(30.0)
    pump(0.1)
    ok("B fewer than 3 cells that are not low: none is called best (2 left at 30x)",
       tp.best_cells() == [] and look(1) == (None, False) and look(0) == (warn, True),
       (tp.best_cells(), look(1), look(0)))
    tp.set_low_bg(1.5)
    pump(0.1)
    TH.apply(APP, "daylight", 10.0)
    tp._fill_table()
    ok("B the light theme: its own green and warning colour",
       look(1) == (TH.current().ok.lower(), False) and look(4) == (TH.current().warn.lower(), True))
    TH.apply(APP, "midnight", 10.0)
    tp._fill_table()
    pump()
    shot = SHOTS / "v45_cells_sorted.png"
    tp.grab().save(str(shot))
    ok(f"B screenshot {shot.name}", shot.exists())


# ======================================================================= C
def part_c(tp):
    print("\n--- C) 'Exclude all cells below this'")
    many = []
    tp.include_many.connect(lambda cells, on: many.append((list(cells), on)))
    ok("C the list is in x bg order: 2 3 4 1 8 6 7 5", shown(tp) == [1, 2, 3, 0, 7, 5, 6, 4],
       shown(tp))
    ok("C the cells below cell 1's row: 8, 6, 7, 5 (as the list is ordered now)",
       tp.cells_below(0) == [7, 5, 6, 4] and tp.cells_below(4) == [] and tp.cells_below(99) == [])
    seen = {}

    def answer(menu, _where):                      # in the person's place
        act = menu.actions()[0]
        seen.update(text=act.text(), on=act.isEnabled(), tip=act.toolTip(), n=len(menu.actions()))
        return act if seen.get("choose") else None
    tp._ask_menu = answer
    try:
        pos = tp.table.visualItemRect(tp.table.item(tp.row_of(0), 1)).center()
        tp._table_menu(pos)
        ok("C right-click on cell 1: 'Exclude all cells below this (3)' - cell 7 is excluded "
           "already; closing the menu changes nothing",
           seen.get("text") == "Exclude all cells below this (3)" and seen.get("on") is True
           and "Undo takes it back" in seen.get("tip", "") and not many, str(seen))
        seen["choose"] = True
        tp._table_menu(pos)
        ok("C choosing it asks the window ONCE for cells 8, 6 and 5 (not the excluded 7)",
           many == [([7, 5, 4], False)], str(many))
        del many[:]
        tp._table_menu(tp.table.visualItemRect(tp.table.item(7, 1)).center())
        ok("C on the last row there is nothing below: the choice is grey and does nothing",
           seen.get("text") == "Exclude all cells below this" and seen.get("on") is False
           and not many, (seen, many))
        tp._table_menu(QPoint(5, tp.table.viewport().height() + 400))
        ok("C a right-click under the last row opens no menu", not many)
        tp.set_sort("cell")
        tp._table_menu(tp.table.visualItemRect(tp.table.item(4, 1)).center())
        ok("C 'below' follows the order shown: by cell number, below cell 5 = cells 6 and 8",
           many == [([5, 7], False)], str(many))
        tp.set_sort("xbg")
    finally:
        del tp._ask_menu
    # the window's side: one step, one Undo
    from peterpiper.gui.clickwin import ClickWindow
    calls = []
    fake = SimpleNamespace(view_comp="nucleus", cells=[{"nucleus": 1} for _ in range(8)],
                           excl={"nucleus": {6}}, _gate_why={"nucleus": {5: "IF rule", 2: "x"}},
                           _push_undo=lambda: calls.append("undo"),
                           _mark_dirty=lambda: calls.append("dirty"),
                           _refresh=lambda: calls.append("refresh"),
                           _sync_traces=lambda: calls.append("traces"),
                           set_status=lambda t: calls.append(t))
    fake.cells[3] = {"cell": 1}                     # cell 4 has no nucleus ROI
    ClickWindow._include_many(fake, [7, 5, 4, 6, 3, 99], False)
    ok("C the window excludes them in ONE step (one Undo), and only what was asked",
       fake.excl["nucleus"] == {4, 5, 6, 7} and calls.count("undo") == 1
       and calls[:4] == ["undo", "dirty", "refresh", "traces"]
       and "3 cells" in calls[-1] and "EXCLUDED" in calls[-1] and "Undo" in calls[-1],
       (fake.excl, calls))
    ok("C ... an excluded cell's old reason is yours now; other cells keep theirs",
       fake._gate_why["nucleus"] == {2: "x"}, str(fake._gate_why))
    del calls[:]
    ClickWindow._include_many(fake, [7, 5, 4], False)
    ok("C nothing to change: no step, nothing to undo", calls == [] and
       fake.excl["nucleus"] == {4, 5, 6, 7}, str(calls))


# ======================================================================= D
def part_d(tp):
    print("\n--- D) the window")
    from peterpiper.gui.clickwin import ClickWindow
    s = Settings()
    fake = SimpleNamespace(settings=s, exp=exp())
    ClickWindow._cell_sort_changed(fake, "cell-")
    ok("D the order you chose is remembered in your settings",
       s.ui_cell_sort == "cell-" and load_settings()[0].ui_cell_sort == "cell-",
       load_settings()[0].ui_cell_sort)
    told = []
    tp.sort_changed.connect(told.append)
    tp.set_sort("include")
    before = shown(tp)
    tp.set_included([0, 1, 2], {})
    pump(0.1)
    ok("D set by the window: no 'you chose' back; a row you tick does not jump away",
       told == [] and before == shown(tp) == [0, 1, 2, 3, 4, 5, 7, 6]
       and tp.table.item(tp.row_of(5), 0).checkState() == Qt.Unchecked, (told, before, shown(tp)))
    tp.set_sort("xbg")
    tp.set_included([k for k in range(8) if k != 6], {6: "excluded by you"})
    pump(0.1)
    hh = tp.table.horizontalHeader()
    fm = hh.fontMetrics()
    ok("D nothing is cut off: no sideways scrolling at 560 px, each title's whole text shown",
       not tp.table.horizontalScrollBar().isVisible()
       and all(hh.sectionSize(c) >= fm.horizontalAdvance(heads(tp)[c]) for c in range(4)),
       [(heads(tp)[c], hh.sectionSize(c), fm.horizontalAdvance(heads(tp)[c])) for c in range(4)])
    tp.clear("")
    ok("D an empty list: no rows, and a click on a title does nothing wrong",
       (click_head(tp, COL_XBG), tp.table.rowCount(), tp.cells_below(0))[1:] == (0, []))
    tp.close()
    # many cells
    rng = np.random.default_rng(45)
    n = 400
    big = panel(made_up(tuple(rng.uniform(1.0, 80.0, n)), tuple(rng.uniform(5.0, 60.0, n))),
                n=n, inc=list(range(n)), why={})
    sc = big._scores()
    t0 = time.time()
    click_head(big, 1)
    click_head(big, COL_XBG)
    dt = time.time() - t0
    order = shown(big)
    ok("D 400 cells: in order by x bg, every cell once, two clicks in well under 3 s",
       sorted(order) == list(range(n)) and all(sc[a] >= sc[b] for a, b in zip(order, order[1:]))
       and len(big.best_cells()) == len([k for k in sc if k not in big.low_cells()]) // 3
       and dt < 3.0, f"{dt:.2f} s")
    print(f"   two clicks on 400 cells: {dt:.2f} s", flush=True)
    big.close()


def main() -> int:
    TH.apply(APP, "midnight", 10.0)
    box = {}
    for name, part in (("A", lambda: box.update(tp=part_a())), ("B", lambda: part_b(box["tp"])),
                       ("C", lambda: part_c(box["tp"])), ("D", lambda: part_d(box["tp"]))):
        try:
            part()
        except Exception as e:                                     # noqa: BLE001
            import traceback
            traceback.print_exc()
            ok(f"part {name} ran without an error", False, repr(e))
    total = N[0] + len(FAILS)
    print(f"\n{N[0]} / {total} checks passed")
    if FAILS:
        print("FAILED: " + "; ".join(FAILS))
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
