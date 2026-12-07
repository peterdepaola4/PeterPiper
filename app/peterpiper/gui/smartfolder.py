"""
4.5 Smart detect on a folder of movies.

Choose a folder: every .nd2 in it and in the folders inside it is found WHERE IT IS
(nothing is moved or copied; each movie's results go next to it, as always). The
movies are grouped by folder and by kind (the same channel names, objective and
pixel size): 'same kind as before' when PeterPiper has a memory for that kind,
'new kind: starts from nothing' otherwise. Tick what to do now, Start.

Then one movie after another is done by answers (smartpick.SmartPick). While you
answer the current movie, the NEXT one is opened and prepared (background,
AUTO-DETECT, the kind's outline, the numbers per cell) - smartpick.advance().
When a movie is done its results are exported in the background (the setting's
export list, else the standard one - as 'Batch analyse'), and the next movie's
first question is there already. 'Stop here' keeps the current movie as an
unfinished analysis and touches none of the movies after it.

No message box waits for a click while this runs (batchdlg._quiet): what the
analysis window would have said is listed with the movie at the end. Your own
settings file is not changed.

    SmartFolderDialog(settings, parent).exec()
    offer_earlier(parent, memory, settings)      'Learn from your earlier analyses?'
Tests: find_movies(), groups_of(), Runner (its `show` hook), EarlierDialog.
"""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence

from PySide6.QtCore import QElapsedTimer, QEventLoop, Qt, QTimer
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QFileDialog, QHBoxLayout,
                               QHeaderView, QLabel, QPushButton, QStackedWidget,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from .. import history
from .. import smartlearn as SL
from .. import userprefs
from ..config import Settings
from ..safety import error_text, folder_problem, plain_path
from . import theme as TH
from . import widgets as W
from .smartpick import SmartPick, advance, apply_plan, new_state, window_idle
from .tips import tip

EXT = ".nd2"
SAME, NEW = "same kind as before", "new kind: starts from nothing"
DONE_WORD = "analysed already"
TICK_HINT = ("Tick the ones to do now. PeterPiper prepares the next movie while you "
             "answer the current one.")
ROWS_SHOWN = 11


# ==========================================================================
#  The movies of a folder
# ==========================================================================
def _read_movie(path: str) -> dict:
    """{channels, um, objective, n_timepoints, emission} of one .nd2 (only read)."""
    from ..nd2io import open_source
    src = open_source(str(path))
    try:
        return dict(channels=[str(c) for c in src.channels], um=float(src.um_per_px),
                    objective=str(getattr(src, "objective", "") or ""),
                    n_timepoints=int(src.n_timepoints),
                    emission=list(getattr(src, "emission_nm", None) or []))
    finally:
        try:
            src.close()
        except Exception:                                          # noqa: BLE001
            pass


def _open_movie(path: str) -> tuple:
    """(source, experiment, a note or '') for the analysis window - the results folder
    as always: next to the movie (your own results place if you chose one); where
    that cannot be written, your results home (said in the note)."""
    from .. import users
    from ..nd2io import describe, open_source
    src = open_source(str(path))
    out, note = users.output_dir(path), ""
    why = folder_problem(out)
    if why is not None:
        alt = users.fallback_output_dir(path)
        if folder_problem(alt) is None:
            note = (f"The results could not be written next to the movie ({why}); they are "
                    f"in {plain_path(alt)}")
            out = alt
    return src, describe(src, out_dir=out), note


read_movie: Callable[[str], dict] = _read_movie          # (tests put made-up movies here)
open_movie: Callable[[str], tuple] = _open_movie


def _done_keys() -> set:
    """The movies (fingerprints) that have an analysis with tracking already."""
    out = set()
    try:
        for key, ent in history._load_index().items():
            for r in (ent or {}).get("runs") or []:
                if r.get("tracked") and Path(history.resolve(r.get("path") or "")).exists():
                    out.add(str(key))
                    break
    except Exception:                                              # noqa: BLE001
        pass
    return out


def find_movies(folder, progress=None) -> dict:
    """Every .nd2 under `folder`: {movies: [{path, name, where, channels, um,
    objective, n_timepoints, emission, key, sig, done}], unread: [(path, why)],
    stopped}. where = the movie's folder below `folder` ('' = the folder itself).
    progress(fraction, text) -> False stops (what was found is returned)."""
    from .. import findfiles
    root = Path(plain_path(str(folder)))
    say = progress or (lambda *_a, **_k: True)
    state = {"stop": False}
    paths: List[str] = []
    walk = findfiles.walk(str(root), lambda name: name.lower().endswith(EXT),
                          stop=lambda: state["stop"])
    try:
        for where, names, share in walk:
            for n in sorted(names):
                paths.append(str(Path(where) / n))
            if not say(0.5 * share, f"Looking for movies ...\n{len(paths)} found - {where}"):
                state["stop"] = True
                break
    finally:
        walk.close()
    if state["stop"]:
        return dict(movies=[], unread=[], stopped=True)
    return read_movies(paths, root, lambda f, text: say(0.5 + 0.5 * f, text))


def read_movies(paths: Sequence[str], root=None, progress=None) -> dict:
    """These .nd2 files as find_movies() gives them (movies you chose yourself:
    root = the folder they are in, or the folder they share)."""
    paths = [plain_path(str(p)) for p in paths]
    if root is None and paths:
        import os
        try:
            root = os.path.commonpath([str(Path(p).parent) for p in paths])
        except ValueError:                       # (different drives)
            root = str(Path(paths[0]).parent)
    root = Path(str(root or "."))
    say = progress or (lambda *_a, **_k: True)
    state = {"stop": False}
    done = _done_keys()
    movies, unread = [], []
    for i, p in enumerate(sorted(paths, key=lambda s: s.lower())):
        if not say(i / max(1, len(paths)), f"Reading the movies ...\nmovie {i + 1} of "
                                           f"{len(paths)} - {Path(p).name}"):
            state["stop"] = True
            break
        try:
            info = dict(read_movie(p))
        except Exception as exc:                                   # noqa: BLE001
            unread.append((p, error_text(exc)))
            continue
        key = str(history.nd2_fingerprint(p).get("quick") or "")
        try:
            where = str(Path(p).parent.relative_to(root))
        except ValueError:
            where = str(Path(p).parent)
        info.update(path=p, name=Path(p).name, where="" if where == "." else where,
                    key=key or p, done=bool(key) and key in done,
                    sig=SL.movie_sig(info["channels"], info["um"], info.get("objective", "")))
        movies.append(info)
    return dict(movies=movies, unread=unread, stopped=state["stop"])


def groups_of(movies: Sequence[dict]) -> List[dict]:
    """The rows of the list: one per folder and kind - {title, movies, channels,
    memory (or None), same}. A group of one movie is named by its file."""
    out: Dict[tuple, dict] = {}
    for m in movies:
        g = out.setdefault((m["where"], m["sig"]), dict(where=m["where"], sig=m["sig"],
                                                        movies=[], channels=m["channels"]))
        g["movies"].append(m)
    rows = []
    for g in out.values():
        first = g["movies"][0]
        mem = SL.find(first["channels"], first["um"], first.get("objective", ""))
        place = " / ".join(Path(g["where"]).parts) if g["where"] else "(this folder)"
        g.update(memory=mem, same=mem is not None,
                 title=first["name"] if len(g["movies"]) == 1 else place)
        rows.append(g)
    rows.sort(key=lambda g: (not g["same"], g["where"].lower(), g["sig"]))
    return rows


def movies_text(n: int, done: int = 0) -> str:
    text = f"{n} movie{'' if n == 1 else 's'}"
    return text + (f" ({done} {DONE_WORD})" if done else "")


def found_text(movies: Sequence[dict]) -> str:
    n = len(movies)
    folders = len({m["where"] for m in movies})
    if not n:
        return "No .nd2 movie found in this folder."
    return (f"{n} movie{'' if n == 1 else 's'} found in {folders} "
            f"folder{'' if folders == 1 else 's'}")


def memory_words(mem: Optional[SL.Memory]) -> str:
    """What PeterPiper knows about a kind, for a hover text."""
    if mem is None:
        return ("PeterPiper has not seen movies with these channels and this objective. The "
                "first movie asks what to outline and on which picture; every cell found is "
                "kept until you have answered enough to learn from.")
    a, n = mem.score()
    text = (f"Done before: {SL.plan_text(mem.plan)}. Remembers {mem.n_cells()} cells of "
            f"{len(mem.movies)} movie{'' if len(mem.movies) == 1 else 's'}.")
    if mem.model() is None:
        text += (f" Nothing learned yet (it needs {SL.MIN_CELLS} cells, at least "
                 f"{SL.MIN_EACH} kept and {SL.MIN_EACH} left out).")
    if n:
        text += f" Its guess was your answer for {a} of the last {n} cells asked."
    return text


# ==========================================================================
#  One movie being prepared
# ==========================================================================
def _pump(ms: int = 15) -> None:
    loop = QEventLoop()
    QTimer.singleShot(int(ms), loop.quit)
    loop.exec()


class Prep:
    """One movie: opened in a thread, then its (hidden) analysis window, then the
    steps that need no answer - driven by a timer until a question is due."""

    def __init__(self, movie: dict, settings: Settings,
                 memory_for: Callable[[dict], Optional[SL.Memory]]) -> None:
        self.movie, self.settings, self.memory_for = movie, settings, memory_for
        self.w = None
        self.st = new_state()
        self.error, self.note = "", ""
        self.plan: Optional[list] = None         # the plan the window was prepared with
        self.state = "opening"                   # opening | working | ask | outline | ready | stuck
        self._got: list = []
        self._quiet = QElapsedTimer()
        self.timer = QTimer()
        self.timer.setInterval(120)
        self.timer.timeout.connect(self.tick)
        self.thread = threading.Thread(target=self._open, name="peterpiper-smart-open",
                                       daemon=True)
        self.thread.start()
        self.timer.start()

    def _open(self) -> None:
        try:
            self._got.append(open_movie(self.movie["path"]))
        except Exception as exc:                                   # noqa: BLE001
            self.error = error_text(exc)

    def make_window(self) -> bool:
        """The analysis window, once the movie is open (the user's thread). False:
        the movie could not be opened (self.error)."""
        if self.w is not None:
            return True
        if self.thread.is_alive():
            return False
        if self.error or not self._got:
            self.error = self.error or "the movie could not be opened"
            self.state = "stuck"
            self.timer.stop()
            return False
        from .clickwin import ClickWindow
        src, exp, self.note = self._got[0]
        try:
            w = ClickWindow(src, exp, Settings(**vars(self.settings)))
        except Exception as exc:                                   # noqa: BLE001
            self.error, self.state = error_text(exc), "stuck"
            self.timer.stop()
            try:
                src.close()
            except Exception:                                      # noqa: BLE001
                pass
            return False
        w._offered = True                        # no 'earlier analyses?' question
        w.export_in_background = False           # its export is waited for (see Runner)
        w.auto_retrack = False
        self.w, self.state = w, "working"
        self._quiet.start()
        return True

    def tick(self) -> None:
        if self.w is None:
            self.make_window()
            return
        w = self.w
        if not window_idle(w):
            self._quiet.restart()
            return
        if self._quiet.elapsed() < 300:          # (jobs the window starts by itself)
            return
        mem = self.memory_for(self.movie)
        if mem is None or not mem.plan:
            self.state = "ask"                   # a new kind: its first questions are due
            self.timer.setInterval(400)          # (looked at again: the movie being
            return                               #  answered may be of this kind)
        if self.plan is None:
            if not apply_plan(w, mem.plan):
                self.state = "ask"
                self.timer.stop()
                return
            self.plan = [dict(p) for p in mem.plan]
            self._quiet.restart()
            return
        if [dict(p) for p in mem.plan] != self.plan:
            self.state = "stale"                 # the kind is done another way now
            self.timer.stop()
            return
        state, _text = advance(w, mem, self.st)
        if state == "busy":
            self.state = "working"
            self._quiet.restart()
            return
        self.state = state
        if state == "outline":                   # (the outline is being asked on the movie
            self.timer.setInterval(400)          #  before this one: looked at again)
        else:
            self.timer.stop()

    def stop(self) -> None:
        self.timer.stop()

    def discard(self) -> None:
        """Not needed after all: closed, and nothing of it is kept."""
        self.stop()
        w, self.w = self.w, None
        if w is not None:
            close_window(w, keep=False)
        elif self._got:
            try:
                self._got[0][0].close()
            except Exception:                                      # noqa: BLE001
                pass


def close_window(w, keep: bool) -> None:
    """Close a hidden analysis window. keep: what was done in it is saved as an
    unfinished analysis (the window's own autosave); else nothing is written."""
    try:
        if not keep:
            w._dirty = False
        w.close()
    except Exception:                                              # noqa: BLE001
        pass

    def gone(w=w) -> None:
        try:
            w.deleteLater()
        except Exception:                                          # noqa: BLE001
            pass
    # not at once: a window made a moment ago still has things of its own start-up
    # waiting (a 0 ms timer of its first fill) - they must find it alive
    QTimer.singleShot(300, gone)


def start_export(w, s: Settings) -> int:
    """The movie's export, as 'Batch analyse' does it: the setting's export list,
    else the standard list. Returns how many items."""
    from ..export import catalog, standard
    comps = w._export_data()
    w.settings.baseline_timepoint = int(min(max(1, s.baseline_timepoint),
                                            w.exp.n_timepoints))
    cat = catalog(comps, w.settings)
    keys_all = {it["key"] for it in cat}
    keys = [k for k in (s.export_list or []) if k in keys_all] or \
        standard(cat, {c: w._prefer_sheets(c, d["M"]) for c, d in comps.items()})
    w._auto_shorten = True                       # long paths: shorter names, no question
    w._run_export(comps, keys)
    return len(keys)


# ==========================================================================
#  The run: one movie after another
# ==========================================================================
class Runner:
    """Does the ticked movies in order. `show(dialog)` shows one movie's questions
    (default: dialog.exec(); a test drives the dialog instead)."""

    def __init__(self, parent: Optional[QWidget], movies: Sequence[dict],
                 settings: Settings) -> None:
        self.parent, self.movies, self.settings = parent, list(movies), settings
        self.rows: List[dict] = []
        self.plans: Dict[str, list] = {}         # kind -> the plan chosen on a card
        self.mems: Dict[str, SL.Memory] = {}     # kind -> its memory, one object per run
        self.current: Optional[SmartPick] = None # the movie being answered
        self.preps: List[str] = []               # (tests) how far each next movie had got
        self.stopped_at: Optional[int] = None
        self.messages: List[str] = []
        self.show: Callable[[SmartPick], None] = lambda dlg: dlg.exec()
        self._exports: List[tuple] = []          # (window, row) still exporting

    # ------------------------------------------------------------- memories
    def memory_for(self, movie: dict) -> Optional[SL.Memory]:
        """The memory this movie is done with: the plan chosen on a card in this run
        (its memory is found or made), else the one used last for its kind."""
        sig = movie["sig"]
        cur = self.current
        if cur is not None and cur.mem is not None and cur.mem.sig == sig                 and not self.plans.get(sig):
            return cur.mem                       # (being answered: its newest answers)
        if sig in self.mems:
            return self.mems[sig]
        plan = self.plans.get(sig)
        if plan:
            got = next((m for m in SL.listing(sig) if m.plan == plan), None)
            if got is None:
                got = SL.Memory(channels=list(movie["channels"]), um=float(movie["um"]),
                                objective=str(movie.get("objective") or ""), plan=plan)
                got.asked_earlier = True         # (asked for this kind in this run)
        else:
            got = SL.find(movie["channels"], movie["um"], movie.get("objective", ""))
        if got is not None:
            self.mems[sig] = got
        return got

    # ------------------------------------------------------------------ run
    def run(self) -> List[dict]:
        from .batchdlg import _quiet
        with _quiet(self.messages):
            try:
                self._run()
            finally:
                self._finish_exports(wait=True)
        return self.rows

    def _run(self) -> None:
        n = len(self.movies)
        nxt: Optional[Prep] = None
        for i, movie in enumerate(self.movies):
            cur = nxt if (nxt is not None and nxt.movie is movie) else None
            if cur is None:
                if nxt is not None:
                    nxt.discard()
                cur = Prep(movie, self.settings, self.memory_for)
            nxt = None
            row = dict(name=movie["name"], path=movie["path"], status="", kept="", out="",
                       asked="", folder="", messages="")
            mem = self.memory_for(movie)
            self.preps.append(cur.state)
            if cur.plan is not None and (
                    mem is None or cur.plan != mem.plan
                    or (cur.st["outlined"] and cur.st["outline_used"] != mem.outline_steps)):
                cur.discard()                    # prepared another way: opened again
                cur = Prep(movie, self.settings, self.memory_for)
            if cur.w is None:
                W.run_with_progress(self.parent, f"Opening {movie['name']} ...",
                                    lambda _p, th=cur.thread: th.join())
                cur.make_window()
            if cur.w is None:
                row["status"] = f"could not be opened: {cur.error}"
                self.rows.append(row)
                cur.discard()
                continue
            cur.stop()                           # the questions take over from here
            if i + 1 < n:
                nxt = Prep(self.movies[i + 1], self.settings, self.memory_for)
            n_msg = len(self.messages)
            dlg = SmartPick(cur.w, mem, dict(movie), self.parent, state=cur.st,
                            where=f"Movie {i + 1} of {n} · {movie['name']}")
            self.current = dlg
            try:
                self.show(dlg)
            finally:
                self.current = None
            self._finish_exports(wait=False)
            if dlg.mem is not None:
                self.mems[movie["sig"]] = dlg.mem
            if dlg.next_plan:
                self.plans[movie["sig"]] = list(dlg.next_plan)
                self.mems.pop(movie["sig"], None)
            w = cur.w
            notes = [cur.note] + self.messages[n_msg:]
            row["messages"] = " | ".join(m.strip().replace("\n", " ")[:300]
                                         for m in notes if m and m.strip())
            sm = getattr(w, "_smart", None) or {}
            if dlg.finished:
                row.update(kept=sm.get("kept", ""), out=sm.get("n", 0) - sm.get("kept", 0),
                           asked=sm.get("asked", ""))
                try:
                    start_export(w, self.settings)
                    row["status"] = "exporting"
                    self._exports.append((w, row))
                except Exception as exc:                           # noqa: BLE001
                    row["status"] = f"done, export failed: {error_text(exc)}"
                    close_window(w, keep=True)
                self.rows.append(row)
            else:                                # Stop here
                row["status"] = "stopped - kept as an unfinished analysis"
                self.rows.append(row)
                close_window(w, keep=True)
                self.stopped_at = i
                break
            dlg.deleteLater()
        if nxt is not None:
            nxt.discard()

    def _finish_exports(self, wait: bool) -> None:
        """Movies whose export has ended: their folder noted, their window closed.
        wait: until every export has ended (a panel says so if it takes a moment)."""
        def sweep() -> None:
            for w, row in list(self._exports):
                if w._busy_now():
                    continue
                folder = str(getattr(w, "_exported", "") or "")
                row["folder"] = folder
                row["status"] = "done" if folder else "done, export failed"
                note = str(getattr(w, "_path_note", "") or "")
                if note and folder:
                    row["messages"] = " | ".join(t for t in (row["messages"], note) if t)
                self._exports.remove((w, row))
                close_window(w, keep=True)
        sweep()
        if not wait or not self._exports:
            return
        panel = W.BusyPanel(self.parent, "Saving the last results ...")
        t = QElapsedTimer()
        t.start()
        try:
            while self._exports and t.elapsed() < 4 * 3600 * 1000:
                if t.elapsed() > 400 and not panel.isVisible():
                    panel.show()
                _pump(30)
                sweep()
        finally:
            panel.close()
            panel.deleteLater()


# ==========================================================================
#  'Learn from your earlier analyses?'
# ==========================================================================
def row_text(row: dict) -> str:
    """'12 Nov 2026 · Cy5, GFP · nucleus · 61 kept, 6 left out'."""
    from .historydlg import when_text
    when = when_text(row.get("saved") or "").rsplit(" ", 1)[0]
    comps = " + ".join({"nucleus": "nucleus", "cell": "whole cell", "cytoplasm": "cytoplasm",
                        "mito": "mitochondria"}.get(c, c) for c in row.get("comps") or [])
    bits = [when, ", ".join(row.get("channels") or []), comps or "no ROIs"]
    if row.get("how") != SL.HOW_OTHER:
        bits.append(f"{row['kept']} kept" + (f", {row['left_out']} left out"
                                             if row["how"] != SL.HOW_HAND or row["left_out"]
                                             else ""))
    return " · ".join(b for b in bits if b)


HOW_TIPS = {
    SL.HOW_HAND: "At least half of its cells were drawn by you. Its cells count as kept; what "
                 "AUTO-DETECT finds on the same picture and you did not have counts as left out.",
    SL.HOW_CHECKED: "Found by AUTO-DETECT, and you left a cell out, removed one or added one "
                    "by hand.",
    SL.HOW_AUTO: "Found by AUTO-DETECT and never changed - it would teach PeterPiper its own "
                 "guess, not yours. Tick it only if you looked at it and it was right.",
    SL.HOW_UNKNOWN: "Saved by an earlier PeterPiper with every cell kept, so it does not say "
                    "whether you chose these cells yourself. Tick it if you did.",
    SL.HOW_OTHER: "It has no outline of the compartment this kind of movie uses.",
    SL.HOW_GONE: "Its movie is not on this computer, so its cells cannot be looked at.",
}


class EarlierDialog(QDialog):
    """The list, then - after learning - what the rule got right on analyses it had
    not seen, with 'Use it' / 'Start from nothing'. Nothing is used without a yes."""

    def __init__(self, parent, mem: SL.Memory, rows: Sequence[dict],
                 settings: Optional[Settings] = None) -> None:
        super().__init__(parent)
        self.mem, self.rows, self.settings = mem, list(rows), settings
        self.learned = 0
        self.examples: List[dict] = []
        self.result: Optional[dict] = None
        self.setWindowTitle("Smart detect")
        self.setModal(True)
        t = TH.current()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 16, 22, 14)
        lay.setSpacing(8)
        self.lbl_q = QLabel("Learn from your earlier analyses?")
        self.lbl_q.setStyleSheet("QLabel{font-size:18pt;font-weight:700;}")
        lay.addWidget(self.lbl_q)
        self.lbl_hint = W.wrapped_label("Only ticked rows teach PeterPiper. Nothing is used "
                                        "without your yes.", muted=True)
        lay.addWidget(self.lbl_hint)
        self.tree = QTreeWidget()
        self.tree.setColumnCount(2)
        self.tree.setHeaderHidden(True)
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        self.tree.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        for r in self.rows:
            it = QTreeWidgetItem([row_text(r), r["how"]])
            if r.get("can"):
                it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
                it.setCheckState(0, Qt.Checked if r.get("tick") else Qt.Unchecked)
            else:
                it.setFlags(it.flags() & ~Qt.ItemIsEnabled)
            for c in (0, 1):
                it.setToolTip(c, HOW_TIPS.get(r["how"], ""))
            it.setForeground(1, QApplication.palette().mid() if not r.get("tick")
                             else QApplication.palette().text())
            self.tree.addTopLevelItem(it)
        rows_h = self.tree.sizeHintForRow(0) if self.rows else 24
        self.tree.setMinimumHeight(min(len(self.rows), ROWS_SHOWN) * max(rows_h, 22) + 8)
        self.tree.setMinimumWidth(700)
        self.tree.itemChanged.connect(lambda *_a: self._count())
        lay.addWidget(self.tree, 1)
        self.lbl_result = W.wrapped_label("")
        self.lbl_result.setStyleSheet(f"QLabel{{color:{t.text};font-size:12pt;}}")
        self.lbl_result.hide()
        lay.addWidget(self.lbl_result)
        brow = QHBoxLayout()
        self.btn_none = W.button("Start from nothing", self.reject,
                                 "Nothing old is used: PeterPiper learns only from the movies "
                                 "you do from now on.")
        self.btn_learn = W.button("Learn", self._learn,
                                  "Read the ticked analyses (one picture of each movie is "
                                  "opened, nothing is changed) and test what was learned on "
                                  "analyses it did not see. You decide afterwards.", strong=True)
        self.btn_use = W.button("Use it", self._use,
                                "Keep what was learned for this kind of movie.", strong=True)
        self.btn_use.hide()
        brow.addStretch(1)
        brow.addWidget(self.btn_none)
        brow.addWidget(self.btn_learn)
        brow.addWidget(self.btn_use)
        lay.addLayout(brow)
        self._count()

    def ticked(self) -> List[dict]:
        return [r for i, r in enumerate(self.rows) if r.get("can")
                and self.tree.topLevelItem(i).checkState(0) == Qt.Checked]

    def _count(self) -> None:
        n = len(self.ticked())
        self.btn_learn.setText(f"Learn from {n} analys{'is' if n == 1 else 'es'}")
        self.btn_learn.setEnabled(n > 0)

    def _learn(self) -> None:
        rows, mem, s = self.ticked(), self.mem, self.settings
        if not rows:
            return
        made: List[dict] = []
        failed: List[str] = []

        def work(progress):
            for i, r in enumerate(rows):
                if not progress(i / len(rows), f"Reading your earlier analyses ...\n"
                                               f"analysis {i + 1} of {len(rows)}"):
                    break
                try:
                    made.append(SL.example_from_run(r["path"], r["nd2"], mem.comp,
                                                    mem.channel, s))
                except Exception as exc:                           # noqa: BLE001
                    failed.append(error_text(exc))
            return made
        W.run_with_progress(self, "Reading your earlier analyses ...", work,
                            stop_text=W.STOP, stop_tip=W.STOP_TIP)
        self.examples = made
        self.result = SL.held_out(list(mem.movies) + made, mem.channels)
        cells = sum(len(m["kept"]) for m in made)
        text = (f"Read {len(made)} analys{'is' if len(made) == 1 else 'es'}: {cells} cells. "
                + SL.held_out_text(self.result))
        if failed:
            text += f" {len(failed)} could not be read ({failed[0]})."
        self.lbl_q.setText("What it learned")
        self.lbl_hint.setText("Measured, not promised: the next movies show how well it "
                              "guesses for you.")
        self.lbl_result.setText(text)
        self.lbl_result.show()
        self.tree.setEnabled(False)
        self.btn_learn.hide()
        self.btn_use.setVisible(bool(made))
        self.btn_use.setDefault(True)

    def _use(self) -> None:
        for m in self.examples:
            self.mem.add_movie(m["key"], m["name"], m["feat"], m["kept"], source="earlier",
                               run=m.get("run", ""))
        self.learned = len(self.examples)
        try:
            SL.save(self.mem)
        except OSError:
            pass
        self.accept()


def offer_earlier(parent, mem: SL.Memory, settings: Optional[Settings] = None) -> int:
    """Ask once for this kind: the list of your earlier analyses of such movies (not
    shown when there is none that could teach). Returns how many were learned from."""
    rows = W.run_with_progress(parent, "Reading your earlier analyses ...",
                               lambda progress: SL.earlier_analyses(mem, progress),
                               stop_text=W.STOP, stop_tip=W.STOP_TIP) or []
    if not any(r.get("can") for r in rows):
        return 0
    dlg = EarlierDialog(parent, mem, rows, settings)
    dlg.exec()
    return int(dlg.learned)


# ==========================================================================
#  What PeterPiper has learned (and 'Forget')
# ==========================================================================
class LearnedDialog(QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("What PeterPiper has learned")
        self.setModal(True)
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(22, 16, 22, 14)
        self.lay.setSpacing(8)
        self.lay.addWidget(W.wrapped_label(
            "One memory per kind of movie, kept on this computer in your own profile. "
            "'Forget' removes it: the next movie of that kind starts from nothing.",
            muted=True))
        self.box = QWidget()
        self.box_lay = QVBoxLayout(self.box)
        self.box_lay.setContentsMargins(0, 0, 0, 0)
        self.box_lay.setSpacing(6)
        self.lay.addWidget(self.box, 1)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(W.button("Close", self.accept, "Close this window."))
        self.lay.addLayout(row)
        self.buttons: List[QPushButton] = []
        self.setMinimumWidth(720)
        self._fill()

    def _fill(self) -> None:
        while self.box_lay.count():
            w = self.box_lay.takeAt(0).widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        self.buttons = []
        mems = [m for m in SL.listing() if m.plan]
        if not mems:
            self.box_lay.addWidget(QLabel("Nothing yet."))
        for m in mems:
            line = QWidget()
            hl = QHBoxLayout(line)
            hl.setContentsMargins(0, 0, 0, 0)
            lb = W.ElidedLabel(m.name(), Qt.ElideMiddle)
            lb.setToolTip(memory_words(m))
            a, n = m.score()
            sub = QLabel(f"{m.n_cells()} cells · {len(m.movies)} movies"
                         + (f" · agreed {a} of last {n}" if n else ""))
            sub.setStyleSheet(f"color:{TH.current().muted};")
            b = QPushButton("Forget")
            b.setAutoDefault(False)
            tip(b, "Remove what was learned for this kind of movie (the file goes to the "
                   "Recycle Bin / Trash). Your analyses are not touched. Click twice.",
                "Forget")
            b.clicked.connect(lambda _c=False, m=m, b=b: self._forget(m, b))
            hl.addWidget(lb, 1)
            hl.addWidget(sub)
            hl.addWidget(b)
            self.box_lay.addWidget(line)
            self.buttons.append(b)

    def _forget(self, mem: SL.Memory, b: QPushButton) -> None:
        if b.text() == "Forget":                 # the first click only arms it
            b.setText("Really forget?")
            return
        SL.forget(mem)
        self._fill()


# ==========================================================================
#  The folder window
# ==========================================================================
class SmartFolderDialog(QDialog):
    def __init__(self, settings: Settings, parent=None, folder: str = "") -> None:
        super().__init__(parent)
        self.settings = settings
        self.folder = ""
        self.movies: List[dict] = []
        self.groups: List[dict] = []
        self.unread: List[tuple] = []
        self.rows: List[dict] = []
        self.runner: Optional[Runner] = None
        self.setWindowTitle("Smart detect a folder of movies")
        self.setModal(True)
        self.resize(900, 560)
        t = TH.current()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 16, 22, 14)
        lay.setSpacing(8)
        self.pages = QStackedWidget()
        lay.addWidget(self.pages, 1)
        # ---- page 0: the movies found
        p0 = QWidget()
        l0 = QVBoxLayout(p0)
        l0.setContentsMargins(0, 0, 0, 0)
        l0.setSpacing(8)
        top = QHBoxLayout()
        self.lbl_folder = W.ElidedLabel("No folder chosen yet", Qt.ElideMiddle)
        self.lbl_folder.setStyleSheet(f"color:{t.muted};")
        self.btn_files = W.button("Choose movies…", self._choose_files,
                                  "One .nd2 file, or several at once. They are done right "
                                  "away, one after another - also a movie that is analysed "
                                  "already (the earlier analysis stays where it is).")
        self.btn_choose = W.button("Choose a folder…", self._choose,
                                   "The folder with your movies. Every .nd2 in it and in the "
                                   "folders inside it is listed - nothing is moved or copied.",
                                   strong=True)
        top.addWidget(self.lbl_folder, 1)
        top.addWidget(self.btn_files)
        top.addWidget(self.btn_choose)
        l0.addLayout(top)
        self.lbl_found = QLabel("Choose a movie, several movies, or a folder.")
        self.lbl_found.setStyleSheet("QLabel{font-size:16pt;font-weight:700;}")
        l0.addWidget(self.lbl_found)
        self.lbl_hint = W.wrapped_label(
            "Movies are found where they are, in the folder and the folders inside it. "
            "Nothing is moved.", muted=True)
        l0.addWidget(self.lbl_hint)
        self.tree = QTreeWidget()
        self.tree.setColumnCount(4)
        self.tree.setHeaderLabels(["Folder", "Movies", "Channels", "Kind of movie"])
        self.tree.setUniformRowHeights(True)
        self.tree.setAlternatingRowColors(True)
        self.tree.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.tree.setTextElideMode(Qt.ElideMiddle)
        hdr = self.tree.header()
        hdr.setStretchLastSection(False)
        hdr.setSectionResizeMode(0, QHeaderView.Stretch)
        for c in (1, 2, 3):
            hdr.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        self.tree.itemChanged.connect(lambda *_a: self._count())
        tip(self.tree, "One row per folder and kind of movie. Open a row (the small arrow) to "
                       "tick single movies.", "The movies found")
        l0.addWidget(self.tree, 1)
        self.chk_again = QCheckBox("Also do the movies that are analysed already")
        tip(self.chk_again, "Off: a movie that has an analysis with tracking is left alone. "
                            "On: it is done again (the earlier analysis stays where it is).",
            "Analysed already")
        self.chk_again.toggled.connect(self._again_toggled)
        self.chk_again.hide()
        l0.addWidget(self.chk_again)
        self.pages.addWidget(p0)
        # ---- page 1: what was done
        p1 = QWidget()
        l1 = QVBoxLayout(p1)
        l1.setContentsMargins(0, 0, 0, 0)
        l1.setSpacing(8)
        self.lbl_done = QLabel("")
        self.lbl_done.setStyleSheet("QLabel{font-size:16pt;font-weight:700;}")
        l1.addWidget(self.lbl_done)
        self.lbl_done_hint = W.wrapped_label("", muted=True)
        l1.addWidget(self.lbl_done_hint)
        self.tree_done = QTreeWidget()
        self.tree_done.setColumnCount(5)
        self.tree_done.setHeaderLabels(["Movie", "Kept", "Left out", "Asked", "What happened"])
        self.tree_done.setRootIsDecorated(False)
        self.tree_done.setUniformRowHeights(True)
        self.tree_done.setAlternatingRowColors(True)
        self.tree_done.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.tree_done.setTextElideMode(Qt.ElideMiddle)
        h1 = self.tree_done.header()
        h1.setStretchLastSection(False)
        h1.setSectionResizeMode(0, QHeaderView.Stretch)
        for c in (1, 2, 3, 4):
            h1.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        l1.addWidget(self.tree_done, 1)
        self.pages.addWidget(p1)
        # ---- the buttons
        brow = QHBoxLayout()
        self.btn_learned = W.button("What PeterPiper has learned…", self._learned,
                                    "The kinds of movie PeterPiper remembers, how well it "
                                    "guesses for each, and 'Forget'.")
        self.btn_cancel = W.button("Cancel", self.reject, "Close without doing anything.")
        self.btn_start = W.button("Start", self._start,
                                  "Do the ticked movies one after another: a few questions "
                                  "per movie, the rest by itself.", strong=True)
        self.btn_start.setEnabled(False)
        brow.addWidget(self.btn_learned)
        brow.addStretch(1)
        brow.addWidget(self.btn_cancel)
        brow.addWidget(self.btn_start)
        lay.addLayout(brow)
        if folder:
            QTimer.singleShot(0, lambda: self.look_in(folder))

    # ---------------------------------------------------------------- finding
    def _choose(self) -> None:
        start = str(userprefs.load("smartdetect").get("folder") or Path.home())
        d = QFileDialog.getExistingDirectory(self, "Choose the folder with your movies", start)
        if d:
            self.look_in(d)

    def _choose_files(self) -> None:
        start = str(userprefs.load("smartdetect").get("folder") or Path.home())
        files, _f = QFileDialog.getOpenFileNames(self, "Choose one movie, or several", start,
                                                 "Nikon movies (*.nd2)")
        if files:
            self.use_files(files)

    def use_files(self, files: Sequence[str]) -> None:
        """Movies you chose yourself: done right away, in the order of their names."""
        got = W.run_with_progress(self, "Reading the movies ...",
                                  lambda progress: read_movies(files, None, progress),
                                  stop_text=W.STOP, stop_tip=W.STOP_TIP)
        got = got or dict(movies=[], unread=[], stopped=True)
        self.movies, self.unread = list(got["movies"]), list(got["unread"])
        self.folder = str(Path(self.movies[0]["path"]).parent) if self.movies else ""
        try:
            if self.folder:
                userprefs.update("smartdetect", folder=self.folder)
        except Exception:                                          # noqa: BLE001
            pass
        self.lbl_folder.setText(plain_path(self.folder) if self.folder else "")
        for m in self.movies:
            m["done"] = False                    # (chosen by name: done, also again)
        self.groups = groups_of(self.movies)
        self._fill(stopped=bool(got.get("stopped")))
        if self.movies and not got.get("stopped"):
            self._start()

    def look_in(self, folder: str) -> None:
        self.folder = str(folder)
        self.lbl_folder.setText(plain_path(self.folder))
        try:
            userprefs.update("smartdetect", folder=self.folder)
        except Exception:                                          # noqa: BLE001
            pass
        got = W.run_with_progress(self, f"Looking for movies in {W.place_name(self.folder)} ...",
                                  lambda progress: find_movies(self.folder, progress),
                                  stop_text=W.STOP, stop_tip=W.STOP_TIP)
        got = got or dict(movies=[], unread=[], stopped=False)
        self.movies, self.unread = list(got["movies"]), list(got["unread"])
        self.groups = groups_of(self.movies)
        self._fill(stopped=bool(got.get("stopped")))

    def _fill(self, stopped: bool = False) -> None:
        self.tree.blockSignals(True)
        self.tree.clear()
        pal = QApplication.palette()
        for g in self.groups:
            n, done = len(g["movies"]), sum(1 for m in g["movies"] if m["done"])
            top = QTreeWidgetItem([g["title"], movies_text(n, done), ", ".join(g["channels"]),
                                   SAME if g["same"] else NEW])
            top.setFlags(top.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsAutoTristate)
            for c in range(4):
                top.setToolTip(c, memory_words(g["memory"]))
            self.tree.addTopLevelItem(top)
            for m in g["movies"]:
                kid = QTreeWidgetItem([m["name"], DONE_WORD if m["done"] else "", "", ""])
                kid.setFlags(kid.flags() | Qt.ItemIsUserCheckable)
                kid.setCheckState(0, Qt.Unchecked if m["done"] else Qt.Checked)
                kid.setData(0, Qt.UserRole, m["path"])
                if m["done"]:
                    kid.setForeground(1, pal.mid())
                top.addChild(kid)
            if not any(not m["done"] for m in g["movies"]):
                top.setCheckState(0, Qt.Unchecked)
        self.tree.blockSignals(False)
        text = found_text(self.movies)
        if stopped:
            text += " (stopped early)"
        self.lbl_found.setText(text)
        hint = TICK_HINT if self.movies else \
            "Choose another folder, or check that the drive with your movies is connected."
        if self.unread:
            hint += (f" {len(self.unread)} file{'' if len(self.unread) == 1 else 's'} could "
                     f"not be read and {'is' if len(self.unread) == 1 else 'are'} not listed.")
        self.lbl_hint.setText(hint)
        self.chk_again.setVisible(any(m["done"] for m in self.movies))
        self.chk_again.blockSignals(True)
        self.chk_again.setChecked(False)
        self.chk_again.blockSignals(False)
        self._count()

    def _again_toggled(self, on: bool) -> None:
        done = {m["path"] for m in self.movies if m["done"]}
        self.tree.blockSignals(True)
        for i in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(i)
            for j in range(top.childCount()):
                kid = top.child(j)
                if kid.data(0, Qt.UserRole) in done:
                    kid.setCheckState(0, Qt.Checked if on else Qt.Unchecked)
        self.tree.blockSignals(False)
        self._count()

    def ticked(self) -> List[dict]:
        """The movies to do, in the list's order."""
        by_path = {m["path"]: m for m in self.movies}
        out = []
        for i in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(i)
            for j in range(top.childCount()):
                kid = top.child(j)
                if kid.checkState(0) == Qt.Checked:
                    out.append(by_path[kid.data(0, Qt.UserRole)])
        return out

    def _count(self) -> None:
        n = len(self.ticked())
        self.btn_start.setText(f"Start with {n} movie{'' if n == 1 else 's'}" if n else "Start")
        self.btn_start.setEnabled(n > 0)

    def _learned(self) -> None:
        LearnedDialog(self).exec()
        if self.movies and self.pages.currentIndex() == 0:
            self.groups = groups_of(self.movies)
            self._fill()

    # ----------------------------------------------------------------- running
    def _start(self) -> None:
        todo = self.ticked()
        if not todo:
            return
        self.runner = Runner(self, todo, self.settings)
        self.setEnabled(False)
        try:
            self.rows = self.runner.run()
        finally:
            self.setEnabled(True)
        self.show_done(len(todo))

    def show_done(self, n_asked_for: int) -> None:
        r = self.runner
        rows = self.rows
        done = [x for x in rows if str(x["status"]).startswith("done")]
        self.tree_done.clear()
        for x in rows:
            it = QTreeWidgetItem([x["name"], str(x["kept"]), str(x["out"]), str(x["asked"]),
                                  str(x["status"])])
            where = f"Results: {plain_path(x['folder'])}" if x["folder"] else ""
            more = "\n".join(t for t in (where, x["messages"]) if t)
            for c in range(5):
                it.setToolTip(c, more)
            self.tree_done.addTopLevelItem(it)
        self.lbl_done.setText(f"Done: {len(done)} movie{'' if len(done) == 1 else 's'}")
        hint = ("Each movie's results are in its own results folder, next to the movie (hover "
                "a row). They are in 'Compare / average saved runs' now.")
        if r is not None and r.stopped_at is not None:
            left = n_asked_for - len(rows)
            hint = (f"You stopped at movie {r.stopped_at + 1}: what you did in it is kept as an "
                    f"unfinished analysis - open that movie to go on by hand. "
                    + (f"The {left} after it were not touched. " if left > 0 else "") + hint)
        self.lbl_done_hint.setText(hint)
        self.pages.setCurrentIndex(1)
        self.btn_start.hide()
        self.btn_cancel.setText("Close")
        self.btn_cancel.setToolTip("Close this window.")
