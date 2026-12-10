"""Background work for the GUI.

Rules (see docs/ui-architecture.md):
  * The GUI thread never runs collectors, report generation, retention/vacuum, or any query that can grow with history.
  * Every worker thread gets its OWN SQLite connection (`RewindService.clone()`, cached per thread) - connections are
    never shared across threads (`check_same_thread=True` enforces this).
  * Results come back through a QObject slot living in the GUI thread, so callbacks always run on the GUI thread.
  * Callers guard against stale results with a generation token (see Screen.load).
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Any, Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot

log = logging.getLogger("rewind.ui.aio")
_LIVE: set = set()


class _Bridge(QObject):
    """Created on the GUI thread; `deliver` is invoked on the GUI thread via a queued connection."""

    done = Signal(object, object)

    def __init__(self, on_ok: Callable, on_err: Callable | None, label: str, t0: float):
        super().__init__()
        self.on_ok, self.on_err, self.label, self.t0 = on_ok, on_err, label, t0
        self.done.connect(self.deliver)

    @Slot(object, object)
    def deliver(self, result: Any, error: Any) -> None:
        _LIVE.discard(self)
        log.debug("task %s finished in %.0f ms", self.label, (time.perf_counter() - self.t0) * 1000)
        try:
            if error is not None:
                (self.on_err or (lambda e: log.error("background task %s failed: %s", self.label, e)))(error)
            else:
                self.on_ok(result)
        finally:
            self.deleteLater()


class _Task(QRunnable):
    def __init__(self, fn: Callable, bridge: _Bridge, use_service: bool):
        super().__init__()
        self.fn, self.bridge, self.use_service = fn, bridge, use_service

    def run(self) -> None:
        try:
            res = self.fn(Aio.service()) if self.use_service else self.fn()
            self.bridge.done.emit(res, None)
        except Exception as exc:  # reported to the GUI thread, never raised in the pool
            self.bridge.done.emit(None, exc)


class Aio:
    pool = QThreadPool()
    pool.setMaxThreadCount(3)
    _local = threading.local()
    _base = None

    @classmethod
    def init(cls, svc) -> None:
        cls._base = svc

    @classmethod
    def service(cls):
        """This worker thread's private service (own SQLite connection)."""
        s = getattr(cls._local, "svc", None)
        if s is None:
            s = cls._base.clone()
            cls._local.svc = s
        return s


def run_query(fn: Callable, on_ok: Callable, on_err: Callable | None = None, label: str = "query", use_service: bool = True) -> None:
    """Run fn(svc) on a pool thread, then on_ok(result) / on_err(exc) on the GUI thread."""
    bridge = _Bridge(on_ok, on_err, label, time.perf_counter())
    _LIVE.add(bridge)
    Aio.pool.start(_Task(fn, bridge, use_service))
