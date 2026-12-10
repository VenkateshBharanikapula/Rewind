"""Long-running jobs (snapshots, diagnostics). Thin wrappers over ui.aio so there is exactly one threading mechanism."""
from __future__ import annotations

from typing import Callable

from rewind.ui.aio import run_query


def run_in_background(fn: Callable[[], object], on_done: Callable[[object, Exception | None], None], parent=None) -> None:
    run_query(fn, lambda r: on_done(r, None), lambda e: on_done(None, e), "job", use_service=False)


def snapshot_in_background(svc, kind: str, on_done, parent=None) -> None:
    """Take a snapshot on a worker thread with its own database connection so the UI never blocks."""
    run_query(lambda w: w.take_snapshot(kind, "manual"), lambda r: on_done(r, None), lambda e: on_done(None, e), f"snapshot:{kind}")
