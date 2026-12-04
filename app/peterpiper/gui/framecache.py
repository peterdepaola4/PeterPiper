"""
PeterPiper 4.3: the movie PRELOADED into memory in the background, as far as this
computer's memory allows - so the time slider and Play run smoothly.

PreloadStore is the window's frame store (gui/frames.FrameStore: two readers
fetch the frame you ask for first) plus:

  * its size comes from the computer's FREE memory (sysmem.frame_budget: at most
    a quarter of it, never so much that the system would swap, at least 3 frames);
  * a preload thread reads every timepoint, nearest the one on screen first
    (then outward, ahead before behind), until the movie - or as much of it as
    fits - is in memory. A frame you ask for is always read before the preload's
    next one; the preload pauses while a long job (tracking) reads the movie;
  * when not everything fits, the frames FARTHEST from the one on screen leave
    first (not the oldest), so the frames around it stay;
  * progress(cached, wanted, total) - "Preloaded 64 / 121" under the slider; the
    hover says how much memory it uses and the limit (info()).
  * close() never waits: the readers stop after the frame they are reading, and
    release(fn) runs fn (closing the movie file) in the background once they have.

Display only: what is measured never comes from here (tracking reads the file).

SMALLER PREVIEWS (4.3, an option for computers whose memory cannot hold the whole
movie): set_small(True) also keeps a smaller copy of EVERY timepoint (each side
2 - 8 x smaller, the least that fits), so the slider and Play run through the
whole movie; the full-size frames nearest the one on screen are still kept, and
the full frame replaces the preview on screen as soon as it is read.
    preview(t) -> Preview or None      ONLY for the image display
    get(t) / get_now(t)                ALWAYS the full frame (or None) - never a
                                       preview: drawing, the badges, background
                                       proposals, the troubleshooter use these
A Preview is not an array on purpose (its pixels are in .planes), so nothing
that draws, tracks, computes or measures can take one for a frame by accident.
"""
from __future__ import annotations

import threading
import time
from typing import Callable, Optional

import numpy as np
from PySide6.QtCore import Signal

from .. import sysmem
from .frames import FrameStore


SMALL_FACTORS = (2, 3, 4, 6, 8)   # smaller previews: each side this many times smaller
SMALL_FLOOR_BYTES = 200_000_000   # the previews may always use this much (or a tenth of
SMALL_FLOOR_SHARE = 0.10          #   the free memory, whichever is less)
SMALL_STOP_BYTES = 400_000_000    # no more previews when less than this is free


class Preview:
    """A smaller DISPLAY copy of one timepoint: .planes (C, h, w) block means of
    f x f pixels, .f, .shape = the full frame's (H, W). Deliberately not an array."""
    __slots__ = ("planes", "f", "shape")

    def __init__(self, planes: np.ndarray, f: int, shape: tuple) -> None:
        self.planes, self.f, self.shape = planes, int(f), (int(shape[0]), int(shape[1]))


def shrink(a: np.ndarray, f: int) -> np.ndarray:
    """(C, H, W) -> (C, H // f, W // f): the mean of every f x f block (display only)."""
    c, h, w = a.shape[0], a.shape[1] // f * f, a.shape[2] // f * f
    b = a[:, :h, :w].reshape(c, h // f, f, w // f, f)
    if np.issubdtype(a.dtype, np.integer):
        return ((b.sum(axis=(2, 4), dtype=np.uint64) + f * f // 2) // (f * f)).astype(a.dtype)
    return b.mean(axis=(2, 4)).astype(a.dtype)


def small_plan(frame_bytes: int, per_frame: int, n_timepoints: int, plan: dict) -> dict:
    """Smaller previews for a movie that does not fit: how small (f), how many of
    them (frames) and how many full-size frames stay beside them (full). The
    previews take what the memory set aside for the movie (plan['budget']) leaves
    after MIN_FRAMES full frames - at least SMALL_FLOOR_BYTES (or a tenth of the
    free memory); the least shrinking with which every timepoint fits is used."""
    T = max(1, int(n_timepoints))
    keep = sysmem.MIN_FRAMES * per_frame
    room = max(plan["budget"] - keep,
               min(SMALL_FLOOR_BYTES, SMALL_FLOOR_SHARE * plan["available"]))
    f, each = SMALL_FACTORS[-1], 1
    for f in SMALL_FACTORS:
        each = int(frame_bytes / (f * f)) + 1
        if T * each <= room:
            break
    frames = int(min(T, room // each))
    full = int(max(sysmem.MIN_FRAMES,
                   min(T, (plan["budget"] - frames * each) // max(1, per_frame))))
    return {"f": int(f), "each": int(each), "frames": frames, "full": full,
            "all": frames >= T, "bytes": frames * each}


class PreloadStore(FrameStore):
    progress = Signal(int, int, int)        # (frames in memory, frames wanted, timepoints)

    def __init__(self, src, n_timepoints: int, frame_bytes: int, preview_f: int = 1,
                 mem: Optional[dict] = None, preload: bool = True) -> None:
        per = int(frame_bytes * (1.0 + (1.0 / preview_f ** 2 if preview_f > 1 else 0.0)))
        self.plan = sysmem.frame_budget(per, n_timepoints, mem)
        # smaller previews (off until set_small(True)); set before the readers start
        self._small: dict = {}                     # t -> Preview
        self._small_f = 0                          # 0 = off
        self._small_n = 0                          # how many previews are kept
        self._small_each = 0
        super().__init__(src, n_timepoints, frame_bytes, budget_bytes=self.plan["budget"],
                         preview_f=preview_f)
        # FrameStore keeps at least 6 frames; 4.3: as many as the budget allows (>= 3)
        self.capacity = int(max(1, min(n_timepoints, self.plan["frames"])))
        self.frame_bytes = int(frame_bytes)
        self.per_frame = per
        self._full_capacity = self.capacity        # without the smaller previews
        self._paused = False
        self._want_preload = bool(preload)
        self._read_s: list = []                    # recent read times (s) - for the hover
        self._last_emit = (-1, -1, -1)
        self._low_now = False                      # the free memory got low while reading
        self._pre = threading.Thread(target=self._preloader, daemon=True,
                                     name="PeterPiper preload")
        self._pre.start()

    # ------------------------------------------------------------ public
    def set_paused(self, on: bool) -> None:
        """Pause the preload (a long job reads the movie meanwhile)."""
        with self._lock:
            self._paused = bool(on)
            self._wake.notify_all()

    def paused(self) -> bool:
        return self._paused

    def wanted(self) -> int:
        """How many frames the preload aims to keep (all, or as many as fit)."""
        return int(min(self.T, self.capacity))

    def cached(self) -> int:
        with self._lock:
            return len(self._cache)

    def done(self) -> bool:
        return self.cached() >= self.wanted() and self.small_cached() >= self._small_n

    def bytes_used(self) -> int:
        with self._lock:
            n, ns = len(self._cache), len(self._small)
        return int(n * self.per_frame + ns * self._small_each)

    def info(self) -> dict:
        """For the hover: cached, wanted, total, used / limit (bytes), free memory
        when the movie opened, low (not everything fits), the plan's text; small_*:
        the smaller previews (on, f, how many are made / kept, their bytes)."""
        n, ns = self.cached(), self.small_cached()
        return dict(cached=n, wanted=self.wanted(), total=self.T,
                    used=n * self.per_frame + ns * self._small_each,
                    limit=self.capacity * self.per_frame + self._small_n * self._small_each,
                    available=self.plan["available"],
                    low=bool(self.plan["low"]), text=self.plan["text"], paused=self._paused,
                    read_s=(float(np.median(self._read_s)) if self._read_s else None),
                    small_on=self.small_on(), small_f=self._small_f, small_cached=ns,
                    small_wanted=self._small_n, small_bytes=ns * self._small_each)

    # ------------------------------------------------- smaller previews (display only)
    def small_offer(self) -> Optional[dict]:
        """What the smaller previews would be (small_plan) when the movie does not
        fit in memory at full size - None when it fits (nothing to offer) or when
        there is no memory even for them."""
        if not self.plan["low"]:
            return None
        p = small_plan(self.frame_bytes, self.per_frame, self.T, self.plan)
        return p if p["frames"] > p["full"] else None

    def small_on(self) -> bool:
        return self._small_f > 1

    def small_cached(self) -> int:
        with self._lock:
            return len(self._small)

    def set_small(self, on: bool) -> bool:
        """Keep a smaller copy of every timepoint for the DISPLAY (see the top of
        this file). Returns whether it is on now (it stays off when the movie fits
        at full size anyway)."""
        p = self.small_offer() if on else None
        with self._lock:
            if p is None:
                self._small_f, self._small_n, self._small_each = 0, 0, 0
                self._small.clear()
                self.capacity = int(max(self.capacity, self._full_capacity)) \
                    if not self._low_now else self.capacity
            else:
                if self._small_f != p["f"]:
                    self._small.clear()
                self._small_f, self._small_n, self._small_each = p["f"], p["frames"], p["each"]
                self.capacity = int(max(1, min(self.capacity, p["full"])))
                f = self._focus
                while len(self._cache) > self.capacity:
                    old = max(self._cache, key=lambda u: (abs(u - f), u < f))
                    self._cache.pop(old, None)
                    self._prev.pop(old, None)
            self._last_emit = (-1, -1, -1)
            self._wake.notify_all()
        self._emit_progress()
        return self.small_on()

    def preview(self, t: int) -> Optional[Preview]:
        """The smaller display copy of timepoint t (None: off / not made yet).
        ONLY for showing the image - never for drawing, tracking or measuring."""
        with self._lock:
            return self._small.get(int(t))

    def release(self, fn: Callable[[], None], wait_s: float = 120.0) -> threading.Thread:
        """4.3: run fn (closing the movie file) in the background once no reader is
        reading any more (at most wait_s) - closing the window never waits for a
        slow disk."""
        def go() -> None:
            for th in list(self._threads) + [self._pre]:
                th.join(wait_s)
            try:
                fn()
            except Exception:                                      # noqa: BLE001
                pass
        th = threading.Thread(target=go, daemon=True, name="PeterPiper movie close")
        th.start()
        return th

    def close(self, wait_s: float = 10.0) -> None:
        """Stop reading. wait_s > 0: wait (up to wait_s) for reads in progress (as
        before); 0: return at once - use release() to close the file afterwards."""
        with self._lock:
            self._closed = True
            self._pending.clear()
            self._cache.clear()                    # the memory goes back at once
            self._prev.clear()
            self._small.clear()
            self._wake.notify_all()
        if wait_s > 0:
            me = threading.current_thread()
            for th in list(self._threads) + [self._pre]:
                if th is not me:
                    th.join(wait_s)

    def request(self, t: int) -> None:
        """As FrameStore, but every waiting thread is woken (the preload waits on the
        same condition: a single notify could wake it instead of a reader, and the
        frame asked for would wait)."""
        if self._closed or not (0 <= t < self.T):
            return
        with self._lock:
            if t in self._cache or t in self._pending or t in self._reading:
                return
            self._pending.add(int(t))
            self._wake.notify_all()

    # ------------------------------------------------------------ inside
    def _order(self, focus: int) -> list:
        """Timepoints nearest the focus first: focus, +1, -1, +2, -2 ... (ahead first)."""
        out = [focus]
        for d in range(1, self.T):
            if focus + d < self.T:
                out.append(focus + d)
            if focus - d >= 0:
                out.append(focus - d)
        return out

    def _room(self) -> bool:
        """Is there still room for one more frame without the system swapping? (The
        free memory is checked again before every frame read for the preload: if it
        got tight - another program, tracking - the preload stops where it is.)"""
        try:
            avail = sysmem.memory()["available"]
        except Exception:                                          # noqa: BLE001
            return True
        if avail - 2 * self.per_frame < sysmem.RESERVE_BYTES:
            self._low_now = True
            self.capacity = max(sysmem.MIN_FRAMES, min(self.capacity, len(self._cache)))
            self.plan = dict(self.plan, low=True,
                             text=f"The computer's free memory got low ({sysmem.gb(avail)}), "
                                  f"so no more of the movie is kept in memory; the other "
                                  f"timepoints are read when you get to them.")
            return False
        return True

    def _room_small(self) -> bool:
        """Room to read one more frame for its smaller preview? (The frame itself is
        only held while it is made smaller.)"""
        try:
            avail = sysmem.memory()["available"]
        except Exception:                                          # noqa: BLE001
            return True
        return avail - self.per_frame - self._small_each >= SMALL_STOP_BYTES

    def _preload_next(self) -> Optional[int]:
        """(lock held) The next timepoint to preload, or None (all wanted ones are in,
        paused, or a frame asked for is waiting - that one goes first). With the
        smaller previews on, every timepoint is read once (nearest first): its
        preview is kept, the frame itself only while it is among the nearest."""
        if self._paused or self._pending or not self._want_preload:
            return None
        want = self.wanted()
        order = self._order(int(min(max(self._focus, 0), self.T - 1)))
        if not self._small_f:
            for t in order[:want]:
                if t not in self._cache and t not in self._reading:
                    return t if self._room() else None
            return None
        full_ok: Optional[bool] = None
        for i, t in enumerate(order):
            if t in self._reading:
                continue
            if i < want and t not in self._cache:
                if full_ok is None:
                    full_ok = self._room()
                    want = self.wanted()
                if full_ok:
                    return t
            if i < self._small_n and t not in self._small:
                return t if self._room_small() else None
        return None

    def _preloader(self) -> None:
        while True:
            with self._lock:
                t = self._preload_next()
                while t is None and not self._closed:
                    self._wake.wait(0.25)
                    t = self._preload_next()
                if self._closed:
                    return
                self._reading.add(t)
            t0 = time.perf_counter()
            try:
                a = np.asarray(self.src.frame(int(t)))
            except Exception:                                      # noqa: BLE001
                a = None
            dt = time.perf_counter() - t0
            if a is not None:
                self._read_s = (self._read_s + [dt])[-20:]
                self._put(int(t), a)
            with self._lock:
                self._reading.discard(t)
                self._wake.notify_all()
            if a is not None and not self._closed:
                self.ready.emit(int(t))
                self._emit_progress()

    def _put(self, t: int, a: np.ndarray) -> None:
        """Into memory; when full, the frames FARTHEST from the one on screen leave
        first (FrameStore: the oldest)."""
        if self._closed:
            return
        try:
            pv = self._make_preview(a)
        except Exception:                                          # noqa: BLE001
            pv = None
        sf, sm = self._small_f, None
        if sf > 1 and a.ndim == 3:                 # the smaller display copy (never measured)
            try:
                sm = Preview(shrink(a, sf), sf, a.shape[1:3])
            except Exception:                                      # noqa: BLE001
                sm = None
        with self._lock:
            if self._closed:
                return
            self._pending.discard(t)
            self._cache[t] = a
            self._cache.move_to_end(t)
            if pv is not None:
                self._prev[t] = pv
            f = self._focus
            while len(self._cache) > self.capacity:
                old = max(self._cache, key=lambda u: (abs(u - f), u < f))
                self._cache.pop(old, None)
                self._prev.pop(old, None)
            if sm is not None and self._small_f == sf:
                self._small[t] = sm
                while len(self._small) > self._small_n:
                    old = max(self._small, key=lambda u: (abs(u - f), u < f))
                    self._small.pop(old, None)

    def _emit_progress(self) -> None:
        n, want, ns = self.cached(), self.wanted(), self.small_cached()
        if (n, want, ns) != self._last_emit:
            self._last_emit = (n, want, ns)
            try:
                self.progress.emit(n, want, self.T)
            except RuntimeError:                                   # the window is gone
                pass

    def _reader(self) -> None:
        """FrameStore's reader, plus a progress report after each frame."""
        while True:
            with self._lock:
                t = self._next()
                while t is None and not self._closed:
                    self._wake.wait()
                    t = self._next()
                if self._closed:
                    return
                self._reading.add(t)
            try:
                a = np.asarray(self.src.frame(int(t)))
            except Exception:                                      # noqa: BLE001
                a = None
            if a is not None:
                self._put(t, a)
            with self._lock:
                self._reading.discard(t)
                self._wake.notify_all()
            if a is not None and not self._closed:
                self.ready.emit(int(t))
                self._emit_progress()
