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
"""
from __future__ import annotations

import threading
import time
from typing import Callable, Optional

import numpy as np
from PySide6.QtCore import Signal

from .. import sysmem
from .frames import FrameStore


class PreloadStore(FrameStore):
    progress = Signal(int, int, int)        # (frames in memory, frames wanted, timepoints)

    def __init__(self, src, n_timepoints: int, frame_bytes: int, preview_f: int = 1,
                 mem: Optional[dict] = None, preload: bool = True) -> None:
        per = int(frame_bytes * (1.0 + (1.0 / preview_f ** 2 if preview_f > 1 else 0.0)))
        self.plan = sysmem.frame_budget(per, n_timepoints, mem)
        super().__init__(src, n_timepoints, frame_bytes, budget_bytes=self.plan["budget"],
                         preview_f=preview_f)
        # FrameStore keeps at least 6 frames; 4.3: as many as the budget allows (>= 3)
        self.capacity = int(max(1, min(n_timepoints, self.plan["frames"])))
        self.per_frame = per
        self._paused = False
        self._want_preload = bool(preload)
        self._read_s: list = []                    # recent read times (s) - for the hover
        self._last_emit = (-1, -1)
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
        return self.cached() >= self.wanted()

    def bytes_used(self) -> int:
        with self._lock:
            n = len(self._cache)
        return int(n * self.per_frame)

    def info(self) -> dict:
        """For the hover: cached, wanted, total, used / limit (bytes), free memory
        when the movie opened, low (not everything fits), the plan's text."""
        n = self.cached()
        return dict(cached=n, wanted=self.wanted(), total=self.T, used=n * self.per_frame,
                    limit=self.capacity * self.per_frame, available=self.plan["available"],
                    low=bool(self.plan["low"]), text=self.plan["text"], paused=self._paused,
                    read_s=(float(np.median(self._read_s)) if self._read_s else None))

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
            self.capacity = max(sysmem.MIN_FRAMES, min(self.capacity, len(self._cache)))
            self.plan = dict(self.plan, low=True,
                             text=f"The computer's free memory got low ({sysmem.gb(avail)}), "
                                  f"so no more of the movie is kept in memory; the other "
                                  f"timepoints are read when you get to them.")
            return False
        return True

    def _preload_next(self) -> Optional[int]:
        """(lock held) The next timepoint to preload, or None (all wanted ones are in,
        paused, or a frame asked for is waiting - that one goes first)."""
        if self._paused or self._pending or not self._want_preload:
            return None
        want = self.wanted()
        order = self._order(int(min(max(self._focus, 0), self.T - 1)))[:want]
        for t in order:
            if t not in self._cache and t not in self._reading:
                return t if self._room() else None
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

    def _emit_progress(self) -> None:
        n, want = self.cached(), self.wanted()
        if (n, want) != self._last_emit:
            self._last_emit = (n, want)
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
