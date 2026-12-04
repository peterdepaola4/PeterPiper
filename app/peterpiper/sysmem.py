"""
PeterPiper 4.3: how much memory and how many processors this computer has - and
so how much of a movie may be kept in memory and how many tracking helpers
(worker processes) may run, so a small laptop never runs out of memory.

No extra packages: Windows asks the system (GlobalMemoryStatusEx, ctypes), macOS
uses sysctl / vm_stat, Linux /proc/meminfo (or os.sysconf).

    memory()                    -> {"total", "available", "how"}   (bytes)
    cpus()                      -> logical processors
    frame_budget(frame_bytes, n_frames)
                                -> {"budget", "frames", "available", "total", "low",
                                    "text"}   the image cache (frames kept in memory)
    track_workers()             -> how many tracking worker processes
    fake(total=None, available=None, cpus=None)   tests: pretend another computer
    gb(n)                       -> "3.2 GB"

The cache may use at most CACHE_SHARE of the memory that is FREE when the movie
opens, and always leaves RESERVE_BYTES (plus what tracking needs) free, so the
system never has to swap. A worker process needs about WORKER_BYTES (Python +
NumPy + SciPy, ~60 - 80 MB, plus the frame windows it is sent); the workers are
limited by the processors (half of them, at most 8) AND by the free memory.
The number of workers never changes a result (each cell's work is the same,
only spread differently) - dev_tests/test_v40_speed.py checks bit-identity.
"""
from __future__ import annotations

import os
import sys
from typing import Optional

CACHE_SHARE = 0.25               # the image cache: at most a quarter of the free memory
RESERVE_BYTES = 1_500_000_000    # always left free (the system, other programs, tracking)
CACHE_MAX_BYTES = 8_000_000_000  # never more than this, however big the computer
MIN_FRAMES = 3                   # the cache keeps at least this many frames (scrubbing)
WORKER_BYTES = 150_000_000       # one tracking worker: ~70 MB + the frame windows sent
MAX_WORKERS = 8

_FAKE: dict = {}


def fake(total: Optional[float] = None, available: Optional[float] = None,
         cpus: Optional[int] = None) -> None:
    """Tests: pretend this computer has `total` / `available` bytes of memory and
    `cpus` processors (None: the real figure). fake() with no arguments ends it."""
    _FAKE.clear()
    if total is not None:
        _FAKE["total"] = int(total)
    if available is not None:
        _FAKE["available"] = int(available)
    if cpus is not None:
        _FAKE["cpus"] = int(cpus)


def gb(n: float) -> str:
    n = float(n or 0)
    if n >= 10e9:
        return f"{n / 1e9:.0f} GB"
    if n >= 1e9:
        return f"{n / 1e9:.1f} GB"
    return f"{n / 1e6:.0f} MB"


# --------------------------------------------------------------------------
#  asking the system
# --------------------------------------------------------------------------
def _windows() -> Optional[tuple]:
    import ctypes
    from ctypes import wintypes

    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
    st = MEMORYSTATUSEX()
    st.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
        return None
    return int(st.ullTotalPhys), int(st.ullAvailPhys)


_MAC_TOTAL: Optional[int] = None      # 4.3: the installed memory, asked once
_MAC_LAST: tuple = (0.0, None)        # (when, the last answer): reused for MAC_KEEP_S
MAC_KEEP_S = 0.5


def _mac_tool(name: str, folder: str) -> str:
    full = f"{folder}/{name}"
    return full if os.path.exists(full) else name


def _mac() -> Optional[tuple]:
    """4.3: asked at most twice a second - on a Mac each answer starts a small
    program, and the preload asks before every frame it reads."""
    global _MAC_TOTAL, _MAC_LAST
    import re
    import subprocess
    import time
    now = time.monotonic()
    if _MAC_LAST[1] is not None and now - _MAC_LAST[0] < MAC_KEEP_S:
        return _MAC_LAST[1]
    if _MAC_TOTAL is None:
        out = subprocess.run([_mac_tool("sysctl", "/usr/sbin"), "-n", "hw.memsize"],
                             capture_output=True, text=True, timeout=5)
        _MAC_TOTAL = int(out.stdout.strip())
    total = _MAC_TOTAL
    vm = subprocess.run([_mac_tool("vm_stat", "/usr/bin")], capture_output=True, text=True,
                        timeout=5).stdout
    m = re.search(r"page size of (\d+) bytes", vm)
    page = int(m.group(1)) if m else os.sysconf("SC_PAGE_SIZE")
    pages = {}
    for line in vm.splitlines():
        k, _, v = line.partition(":")
        v = v.strip().rstrip(".")
        if v.isdigit():
            pages[k.strip().lower()] = int(v)
    # free + inactive + speculative + purgeable: what can be had without swapping
    avail = sum(pages.get(k, 0) for k in ("pages free", "pages inactive",
                                          "pages speculative", "pages purgeable")) * page
    _MAC_LAST = (now, (total, min(total, avail)))
    return _MAC_LAST[1]


def _linux() -> Optional[tuple]:
    info = {}
    with open("/proc/meminfo", encoding="ascii") as f:
        for line in f:
            k, _, v = line.partition(":")
            parts = v.split()
            if parts and parts[0].isdigit():
                info[k.strip()] = int(parts[0]) * 1024
    total = info.get("MemTotal")
    avail = info.get("MemAvailable", info.get("MemFree"))
    return (total, avail) if total and avail is not None else None


def _sysconf() -> Optional[tuple]:
    page = os.sysconf("SC_PAGE_SIZE")
    return (os.sysconf("SC_PHYS_PAGES") * page, os.sysconf("SC_AVPHYS_PAGES") * page)


def memory() -> dict:
    """{"total": bytes, "available": bytes (free now, without swapping), "how": where
    the figures came from}. Unknown: total 8 GB / available 2 GB are assumed (a
    careful guess)."""
    got, how = None, ""
    tries = ([("Windows", _windows)] if sys.platform == "win32" else
             [("macOS", _mac)] if sys.platform == "darwin" else
             [("Linux", _linux)]) + [("sysconf", _sysconf)]
    for name, fn in tries:
        try:
            got = fn()
        except Exception:                                          # noqa: BLE001
            got = None
        if got and got[0] and got[1] is not None:
            how = name
            break
    if not got:
        got, how = (8_000_000_000, 2_000_000_000), "assumed"
    total, avail = int(got[0]), int(got[1])
    if "total" in _FAKE:
        total, how = _FAKE["total"], "test"
    if "available" in _FAKE:
        avail, how = _FAKE["available"], "test"
    return {"total": total, "available": max(0, min(avail, total)), "how": how}


def cpus() -> int:
    if "cpus" in _FAKE:
        return max(1, _FAKE["cpus"])
    return max(1, int(os.cpu_count() or 2))


# --------------------------------------------------------------------------
#  what follows from it
# --------------------------------------------------------------------------
def frame_budget(frame_bytes: int, n_frames: int, mem: Optional[dict] = None) -> dict:
    """How many frames of frame_bytes the image cache may keep: at most CACHE_SHARE
    of the free memory, never eating into RESERVE_BYTES, never more than
    CACHE_MAX_BYTES; at least MIN_FRAMES (a few frames to scrub between - on a
    computer that low on memory the rest load one at a time when shown).
    Returns budget (bytes), frames, available, total, low (fewer than every frame
    fit) and a short text for the hover."""
    mem = mem or memory()
    avail, total = mem["available"], mem["total"]
    fb = max(1, int(frame_bytes))
    n = max(1, int(n_frames))
    budget = min(CACHE_SHARE * avail, max(0.0, avail - RESERVE_BYTES), CACHE_MAX_BYTES)
    frames = int(max(MIN_FRAMES, min(n, budget // fb)))
    used = frames * fb
    low = frames < n
    if low:
        text = (f"{frames} of {n} timepoints fit in the memory set aside for the movie "
                f"({gb(used)}: a quarter of the {gb(avail)} free on this computer). The "
                f"others are read when you get to them.")
    else:
        text = (f"The whole movie fits in memory ({gb(n * fb)}; up to {gb(budget)} - a "
                f"quarter of the {gb(avail)} free on this computer - may be used).")
    return {"budget": int(max(budget, used)), "frames": frames, "available": avail,
            "total": total, "low": low, "text": text, "frame_bytes": fb}


def track_workers(mem: Optional[dict] = None, n_cpus: Optional[int] = None,
                  frame_bytes: int = 0) -> int:
    """How many tracking worker processes: half the processors (at most
    MAX_WORKERS) - and only as many as the free memory carries (each
    WORKER_BYTES; RESERVE_BYTES and two frames for the window itself stay free).
    1 = no worker processes (the tracker works one cell after another)."""
    mem = mem or memory()
    c = cpus() if n_cpus is None else max(1, int(n_cpus))
    by_cpu = min(MAX_WORKERS, max(1, c // 2))
    spare = mem["available"] - RESERVE_BYTES - 2 * max(0, int(frame_bytes))
    by_mem = int(max(0, spare) // WORKER_BYTES)
    return int(max(1, min(by_cpu, by_mem)))


def describe() -> str:
    """One line for the hover / a report: memory, processors and what follows."""
    m = memory()
    return (f"{gb(m['total'])} memory ({gb(m['available'])} free), {cpus()} processors: "
            f"{track_workers(m)} tracking helper(s)")
