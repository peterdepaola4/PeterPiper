"""
PeterPiper 4.4 - one colour theme of your own (themegift.py).

A) the colour depends on the hour: two names made in the same hour get the same one;
   over many hours every colour is one of the colour themes and several come up
B) it cannot be re-rolled: asked again -> the same; the name removed and made again ->
   the same (also when its folder is gone); the user's own folder wins (a profile from
   another computer); a damaged list on the computer is survived
C) many new names in a day: after MANY_NEW the next new names get the colour given last,
   whatever the hour; a day later a new draw again; names that were here before 4.4 are
   not counted as new
D) the theme lists: the two basic themes + this user's colour can be chosen, every other
   colour theme is shown locked; nobody chosen: only the basic two; found palettes: all
"""
from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "_out" / "v44_themegift"
shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir(parents=True)
os.environ["PETERPIPER_HOME"] = str(OUT / "home")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(REPO / "app"))

from peterpiper import achievements as A          # noqa: E402
from peterpiper import themegift as TG            # noqa: E402
from peterpiper import userprefs, users           # noqa: E402
from peterpiper.gui import theme as TH            # noqa: E402

N, FAILS = [0], []
COLOURS = [n for n in TH.THEMES if n not in TH.BASIC]
T0 = 1_800_000_000.0                               # a made-up moment
HOUR = 3600.0


def ok(name, cond, info=""):
    N[0] += 1
    print(("PASS " if cond else "FAIL ") + name + (f"  [{info}]" if info else ""), flush=True)
    if not cond:
        FAILS.append(name)


def new(name, t):
    """A name made new at time t (as users.add_user does), and its colour."""
    TG._cache.clear()
    TG.note_new_user(name, now=t)
    return TG.gift(name, COLOURS, now=t)


def ledger():
    return json.loads((users.base_dir() / TG.LEDGER).read_text(encoding="utf-8"))


def fresh():
    """An empty computer."""
    shutil.rmtree(users.base_dir(), ignore_errors=True)
    users.base_dir().mkdir(parents=True)
    TG._cache.clear()


def part_a():
    print("\n=== A) the colour depends on the hour ===", flush=True)
    fresh()
    a = new("Sam", T0 + 60)
    b = new("Alex", T0 + 50 * 60)
    hour0 = T0 - T0 % HOUR
    ok("A two names made in the same hour get the same colour", a == b and a in COLOURS,
       f"{a} {b}")
    salt = ledger()["salt"]
    seen = [TG.draw(salt, int(hour0 // HOUR) + i, COLOURS) for i in range(200)]
    ok("A every hour gives one of the colour themes; over many hours most come up",
       set(seen) <= set(COLOURS) and len(set(seen)) >= len(COLOURS) - 3, str(len(set(seen))))
    ok("A never one of the two basic themes", not set(seen) & set(TH.BASIC))
    ok("A the same hour always gives the same colour on this computer",
       TG.draw(salt, 123456, COLOURS) == TG.draw(salt, 123456, COLOURS))
    ok("A another computer (another random number) need not give the same",
       [TG.draw("other-computer", int(hour0 // HOUR) + i, COLOURS) for i in range(200)] != seen)
    ok("A the list on the computer holds the name, the colour and no more",
       set(ledger()) == {"salt", "gifts", "made"} and ledger()["gifts"]["sam"]["theme"] == a
       and set(ledger()["gifts"]["sam"]) == {"theme", "at", "new"})


def part_b():
    print("\n=== B) it cannot be re-rolled ===", flush=True)
    fresh()
    users.add_user("Sam")
    users.activate("Sam")
    TG._cache.clear()
    a = TG.gift("Sam", COLOURS, now=T0)
    again = []
    for i in range(1, 30):
        TG._cache.clear()
        again.append(TG.gift("Sam", COLOURS, now=T0 + i * 7 * HOUR))
    ok("B asked again at 29 other hours: always the same colour", set(again) == {a}, a)
    own = userprefs.path_for("Sam", TG.TOPIC)
    ok("B it is kept in the user's own folder too",
       json.loads(own.read_text(encoding="utf-8")) == {"theme": a})
    users.remove_user("Sam")
    users.add_user("Sam")                          # made again
    TG._cache.clear()
    ok("B the name removed and made again: the same colour",
       TG.gift("Sam", COLOURS, now=T0 + 300 * HOUR) == a)
    own.unlink()                                   # their folder's note is gone
    TG._cache.clear()
    ok("B ... also when the note in their folder is gone (the computer's list knows)",
       TG.gift("sam", COLOURS, now=T0 + 301 * HOUR) == a
       and json.loads(own.read_text(encoding="utf-8")) == {"theme": a})
    # a profile that comes from another computer brings its colour along
    other = next(c for c in COLOURS if c != a)
    users.add_user("Jo")
    userprefs.path_for("Jo", TG.TOPIC).write_text(json.dumps({"theme": other}),
                                                  encoding="utf-8")
    TG._cache.clear()
    ok("B a colour already in the user's own folder wins (a profile from another computer)",
       TG.gift("Jo", COLOURS, now=T0) == other and ledger()["gifts"]["jo"]["theme"] == other)
    userprefs.path_for("Jo", TG.TOPIC).write_text(json.dumps({"theme": "not-a-theme"}),
                                                  encoding="utf-8")
    TG._cache.clear()
    ok("B a name that is no theme in that file is not believed (the list's colour stays)",
       TG.gift("Jo", COLOURS, now=T0) == other)
    (users.base_dir() / TG.LEDGER).write_text("{ this is not json", encoding="utf-8")
    TG._cache.clear()
    ok("B a damaged list on the computer: the colours in the folders still hold, no error",
       TG.gift("Sam", COLOURS, now=T0) == a and TG.gift("Jo", COLOURS, now=T0) in COLOURS
       and set(ledger()) == {"salt", "gifts", "made"})
    ok("B no name, or no colours: nothing", TG.gift(None, COLOURS) == ""
       and TG.gift("", COLOURS) == "" and TG.gift("Sam", []) == "")


def part_c():
    print("\n=== C) many new names in a day ===", flush=True)
    fresh()
    names = ["P1", "P2", "P3", "P4", "P5", "P6"]
    got = [new(n, T0 + i * 2 * HOUR + 5) for i, n in enumerate(names)]   # 2 h apart
    salt = ledger()["salt"]
    want = [TG.draw(salt, int((T0 + i * 2 * HOUR + 5) // HOUR), COLOURS) for i in range(6)]
    ok(f"C the first {TG.MANY_NEW} new names of a day each get their hour's colour",
       got[:TG.MANY_NEW] == want[:TG.MANY_NEW], str(got[:TG.MANY_NEW]))
    ok("C every further new name that day gets the colour given last - no new draw",
       got[TG.MANY_NEW:] == [got[TG.MANY_NEW - 1]] * (6 - TG.MANY_NEW), str(got))
    # made and removed and made under other names, 40 times in one afternoon
    spam = {new(f"Try {i}", T0 + 12 * HOUR + i * 61) for i in range(40)}
    ok("C forty more names in one afternoon: still that one colour",
       spam == {got[TG.MANY_NEW - 1]}, str(spam))
    later = T0 + 12 * HOUR + 40 * 61 + TG.DAY_S + 2 * HOUR
    d = new("Next week", later)
    ok("C a day later a new name gets its own hour's colour again",
       d == TG.draw(salt, int(later // HOUR), COLOURS), d)
    # names that were here before 4.4 are not 'new': each gets its hour, never the rule
    TG._cache.clear()
    old = [TG.gift(f"Old {i}", COLOURS, now=later + (i + 1) * HOUR) for i in range(8)]
    ok("C names from before 4.4 (never 'made' here) each get the colour of the hour they "
       "first start in", old == [TG.draw(salt, int((later + (i + 1) * HOUR) // HOUR), COLOURS)
                                 for i in range(8)], str(len(set(old))))
    users.add_user("Really New")
    ok("C users.add_user notes a new name", any(m[0] == "really new" for m in ledger()["made"]))


def part_d():
    print("\n=== D) the theme lists ===", flush=True)
    fresh()
    users._current = None
    ok("D nobody chosen yet: only the two basic themes", TH.available_names() == list(TH.BASIC))
    users.add_user("Sam")
    users.activate("Sam")
    TG._cache.clear()
    names = TH.available_names()
    ok("D a user: the two basic themes and ONE colour theme", names[:2] == list(TH.BASIC)
       and len(names) == 3 and names[2] in COLOURS, str(names))
    ok("D every other colour theme is shown locked",
       TH.locked_names() == [c for c in COLOURS if c != names[2]]
       and len(TH.locked_names()) == len(COLOURS) - 1)
    ok("D the same again the next time the list is made", TH.available_names() == names)
    users.add_user("Alex")
    users.activate("Alex")
    ok("D another user made in the same hour: the same colour",
       TH.available_names() == names, str(TH.available_names()))
    A.unlock("palettes")
    ok("D once the palettes are found: every theme, nothing locked",
       set(TH.available_names()) == set(TH.THEMES) and not TH.locked_names())
    users.activate("Sam")
    ok("D ... per user: Sam still has the basic two and the one colour",
       TH.available_names() == names)


if __name__ == "__main__":
    for part in (part_a, part_b, part_c, part_d):
        try:
            part()
        except Exception as exc:                                   # noqa: BLE001
            import traceback
            traceback.print_exc()
            ok(f"{part.__name__} ran without an error", False, repr(exc))
    print(f"\n{N[0] - len(FAILS)} / {N[0]} checks passed")
    sys.exit(1 if FAILS else 0)
