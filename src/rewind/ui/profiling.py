"""Built-in responsiveness instrumentation (enable with REWIND_PROFILE=1).

* StallWatchdog: a 50 ms heartbeat on the GUI thread. If the event loop is blocked longer than `threshold_ms`, it logs how long,
  and which screen/action was active - this finds freezes without a debugger.
* span(label): times a block (screen construction, navigation, refresh) and aggregates min/avg/max.
Results go to the rewind log and `report()`; scripts/gui_bench.py prints them as a table.
"""
from __future__ import annotations

import logging
import os
import time
from contextlib import contextmanager

from PySide6.QtCore import QObject, QTimer

log = logging.getLogger("rewind.profile")
ENABLED = os.environ.get("REWIND_PROFILE") == "1"
_SPANS: dict[str, list[float]] = {}


@contextmanager
def span(label: str):
    t0 = time.perf_counter()
    try:
        yield
    finally:
        ms = (time.perf_counter() - t0) * 1000
        _SPANS.setdefault(label, []).append(ms)
        if ENABLED and ms > 30:
            log.info("span %-34s %7.1f ms", label, ms)


def report() -> dict[str, dict[str, float]]:
    return {k: {"n": len(v), "min": min(v), "avg": sum(v) / len(v), "max": max(v)} for k, v in sorted(_SPANS.items())}


class StallWatchdog(QObject):
    def __init__(self, context=lambda: "", threshold_ms: int = 120, parent=None):
        super().__init__(parent)
        self.context, self.threshold = context, threshold_ms
        self.stalls: list[tuple[float, str]] = []
        self._last = time.perf_counter()
        self._t = QTimer(self, interval=50)
        self._t.timeout.connect(self._tick)

    def start(self) -> None:
        self._last = time.perf_counter()
        self._t.start()

    def stop(self) -> None:
        self._t.stop()

    def _tick(self) -> None:
        now = time.perf_counter()
        late = (now - self._last) * 1000 - 50
        self._last = now
        if late > self.threshold:
            self.stalls.append((late, self.context()))
            log.warning("GUI thread stalled %.0f ms (context: %s)", late, self.context())
