# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/core/loop_watchdog.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import gc
import logging
import sys
import threading
import time
import traceback
from collections import Counter, deque
from dataclasses import dataclass, field
from types import FrameType
from app.core.background import spawn
logger = logging.getLogger(__name__)
_IDLE_FILES = ('selectors.py', 'windows_events.py', 'runners.py')
_IDLE_FUNCS = {'poll', 'run_until_complete', '_run_once', 'select', '_poll', 'run_forever'}
_STACK_DEPTH = 25
def _path(frame: FrameType) -> str:
    return frame.f_code.co_filename.replace('\\', '/')
def _is_idle(frame: FrameType) -> bool:
    filename = _path(frame)
    if filename.endswith(_IDLE_FILES):
        return True
    else:
        return '/asyncio/' in filename and frame.f_code.co_name in _IDLE_FUNCS
def _label(frame: FrameType) -> str:
    f = frame
    while f is not None:
        path = _path(f)
        if '/app/' in path and '/site-packages/' not in path:
            return f"{path.split('/app/', 1)[1]}:{f.f_code.co_name}"
        f = f.f_back
    return f"{_path(frame).rsplit('/', 1)[(-1)]}:{frame.f_code.co_name}"
def _format(frame: FrameType) -> str:
    return ''.join(traceback.format_stack(frame, limit=_STACK_DEPTH))
def _current_task(loop: asyncio.AbstractEventLoop | None) -> str:
    # irreducible cflow, using cdg fallback
    # ***<module>._current_task: Failure: Compilation Error
    current = getattr(asyncio.tasks, '_current_tasks', None)
    task = current.get(loop) if isinstance(current, dict) and loop is not None else None
    if task is None:
        return '-'
        frame = getattr(task.get_coro(), 'cr_frame', None)
        where = f"{_path(frame).rsplit('/', 1)[(-1)]}:{frame.f_code.co_name}:{frame.f_lineno}" if frame else '-'
        return f'{task.get_name()}: {where}'
        except (AttributeError, TypeError, ValueError, RuntimeError):
                return '?'
                pass
@dataclass
class _Window:
    started: float
    cpu_started: float | None = None
    max_lag: float = 0.0
    stalls: int = 0
    gc_stalls: int = 0
    samples: int = 0
    busy: Counter[str] = field(default_factory=Counter)
    stacks: dict[str, str] = field(default_factory=dict)
class LoopWatchdog:
    def __init__(self, *, interval: float=0.5, stall_after: float=0.3, window: float=600.0, cpu_threshold: float=0.25, cooldown: float=1800.0, sample_every: float=0.5, skip_first_window: bool=True) -> None:
        self.interval = interval
        self.stall_after = stall_after
        self.window = window
        self.cpu_threshold = cpu_threshold
        self.cooldown = cooldown
        self.sample_every = sample_every
        self.skip_first_window = skip_first_window
        self._task = None
        self._thread = None
        self._stop = threading.Event()
        self._loop = None
        self._loop_thread_id = None
        self._beat_at = 0.0
        self._beat_cpu = 0.0
        self._beats = 0
        self._last_lag = 0.0
        self._last_stall_log = float('-inf')
        self._last_load_log = float('-inf')
        self._gc_started = None
        self._gc_runs = deque(maxlen=200)
    def _on_gc(self, phase: str, info: dict[str, int]) -> None:
        if info.get('generation') != 2:
            return
        else:
            now = time.monotonic()
            if phase == 'start':
                self._gc_started = now
            else:
                if self._gc_started is not None:
                    self._gc_runs.append((self._gc_started, now))
                    self._gc_started = None
    def _gc_overlap(self, since: float, until: float) -> float:
        runs = list(self._gc_runs)
        running = self._gc_started
        if running is not None:
            runs.append((running, until))
        return sum((max(0.0, min(end, until) - max(start, since)) for start, end in runs))
    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()
    def start(self) -> None:
        if self.running:
            return
        else:
            self._loop = asyncio.get_running_loop()
            self._loop_thread_id = threading.get_ident()
            self._stop.clear()
            self._beat_at = time.monotonic()
            self._beat_cpu = time.thread_time()
            self._beats = 0
            if self._on_gc not in gc.callbacks:
                gc.callbacks.append(self._on_gc)
            self._task = spawn(self._heartbeat(), name='loop-watchdog-heartbeat')
            self._thread = threading.Thread(target=self._watch, name='loop-watchdog', daemon=True)
            self._thread.start()
            logger.info('Loop watchdog started: stall > %d ms, main thread CPU > %d%% over %d s', self.stall_after * 1000, self.cpu_threshold * 100, self.window)
    async def stop(self) -> None:
        self._stop.set()
        if self._on_gc in gc.callbacks:
            gc.callbacks.remove(self._on_gc)
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        if self._thread is not None:
            await asyncio.to_thread(self._thread.join, 2.0)
            self._thread = None
    async def _heartbeat(self) -> None:
        while not self._stop.is_set():
            before = time.monotonic()
            await asyncio.sleep(self.interval)
            now = time.monotonic()
            self._last_lag = max(0.0, now - before - self.interval)
            self._beat_cpu = time.thread_time()
            self._beat_at = now
            self._beats += 1
    def _loop_frame(self) -> FrameType | None:
        if self._loop_thread_id is None:
            return
        else:
            return sys._current_frames().get(self._loop_thread_id)
    def _watch(self) -> None:
        try:
            self._run_watch()
        except Exception:
            logger.warning('Loop watchdog stopped by an error', exc_info=True)
            return None
    def _run_watch(self) -> None:
        # ***<module>.LoopWatchdog._run_watch: Failure: Different control flow
        tick = min(0.1, self.interval / 4, self.stall_after / 3)
        win = _Window(started=time.monotonic())
        first_window = True
        next_sample = win.started
        stall = None
        while not self._stop.wait(tick):
            while True:
                if self._loop is None or self._loop.is_closed():
                    return None
                else:
                    now = time.monotonic()
                    beats = self._beats
                    if win.cpu_started is None and beats:
                            win.cpu_started, win.started = (self._beat_cpu, self._beat_at)
                    late = now - self._beat_at - self.interval
                    if stall is None and beats and (late > self.stall_after):
                        frame = self._loop_frame()
                        if frame is not None and (not _is_idle(frame)):
                                stall = (beats, _label(frame), f'{_format(frame)}current task {_current_task(self._loop)}', self._beat_at)
                        del frame
                    else:
                        if stall is not None and beats != stall[0]:
                                win.stalls += 1
                                gc_s = self._gc_overlap(stall[3], now)
                                if gc_s >= 0.5 * self._last_lag:
                                    win.gc_stalls += 1
                                self._log_stall(now, stall[1], stall[2], gc_s)
                                stall = None
                    if now >= next_sample:
                        next_sample = now + self.sample_every
                        frame = self._loop_frame()
                        if frame is not None:
                            win.samples += 1
                            if not _is_idle(frame):
                                label = _label(frame)
                                win.busy[label] += 1
                                if label not in win.stacks or win.busy[label] % 20 == 1:
                                    win.stacks[label] = _format(frame)
                        del frame
                    win.max_lag = max(win.max_lag, self._last_lag)
                    if now - win.started >= self.window and win.cpu_started is not None:
                            self._close_window(win, now, first_window)
                            first_window = False
                            win = _Window(started=self._beat_at, cpu_started=self._beat_cpu)
    def _log_stall(self, now: float, label: str, stack: str, gc_s: float=0.0) -> None:
        if now - self._last_stall_log < self.cooldown:
            return
        else:
            self._last_stall_log = now
            gc_note = f' [gc gen2 {gc_s * 1000:.0f} ms]' if gc_s > 0 else ''
            logger.warning('Event loop blocked for %d ms in %s%s; main thread stack:\n%s', self._last_lag * 1000, label, gc_note, stack)
    def _close_window(self, win: _Window, now: float, first: bool) -> None:
        # ***<module>.LoopWatchdog._close_window: Failure: Different control flow
        span = self._beat_at - win.started
        if span <= 0 or win.cpu_started is None:
            return None
        else:
            cpu = (self._beat_cpu - win.cpu_started) / span
            top = win.busy.most_common(3)
            busy_share = sum(win.busy.values()) / win.samples if win.samples else 0.0
            top_text = ', '.join((f'{name} {count * 100 // max(win.samples, 1)}%' for name, count in top)) or '-'
            gc_runs = [(a, b) for a, b in list(self._gc_runs) if b >= win.started]
            gc_max = max((b - a for a, b in gc_runs), default=0.0)
            gc_sum = sum((b - a for a, b in gc_runs))
            logger.info('Loop watchdog: main thread CPU %d%%, busy in %d%% of samples, max lag %d ms, %d stalls (%d in gc gen2) over %d s; gc gen2: %d runs, max %d ms, total %d ms; top: %s', cpu * 100, busy_share * 100, win.max_lag * 1000, win.stalls, win.gc_stalls, span, len(gc_runs), gc_max * 1000, gc_sum * 1000, top_text)
            if cpu <= self.cpu_threshold or (first and self.skip_first_window):
                return None
            else:
                if now - self._last_load_log < self.cooldown:
                    return
                else:
                    self._last_load_log = now
                    stack = win.stacks.get(top[0][0], '') if top else ''
                    logger.warning('Main thread busy: %d%% of a core over %d s (threshold %d%%); top: %s; stack of %s:\n%s', cpu * 100, span, self.cpu_threshold * 100, top_text, top[0][0] if top else '-', stack)
watchdog = LoopWatchdog()