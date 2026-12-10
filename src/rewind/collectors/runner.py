"""Runs collectors in isolation with timeouts; a failing collector never breaks the others."""
from __future__ import annotations

import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout
from typing import Callable, Sequence

from rewind.collectors.base import CollectContext, Collector
from rewind.core.clock import utcnow
from rewind.core.errors import CollectorFailure
from rewind.domain.models import CollectionResult, CollectorError

log = logging.getLogger("rewind.collectors")


def _failed(c: Collector, code: str, message: str, status: str = "failed") -> CollectionResult:
    return CollectionResult(
        collector=c.name, version=c.version, status=status, source=c.source,
        entity_types=c.entity_types, errors=[CollectorError(code, message)],
    )


def _run_one(c: Collector, ctx: CollectContext, clock: Callable) -> CollectionResult:
    start = time.monotonic()
    try:
        ok, why = c.available()
        if not ok:
            r = _failed(c, "UNAVAILABLE", why, status="skipped")
        else:
            r = c.collect(ctx)
    except CollectorFailure as exc:
        r = _failed(c, exc.code, str(exc))
    except PermissionError as exc:
        r = _failed(c, "ACCESS_DENIED", str(exc) or "Access denied")
    except TimeoutError as exc:
        r = _failed(c, "TIMEOUT", str(exc) or "timed out")
    except Exception as exc:  # collectors must never crash the app
        log.exception("collector %s crashed", c.name)
        r = _failed(c, type(exc).__name__.upper(), str(exc)[:300])
    r.duration_ms = int((time.monotonic() - start) * 1000)
    r.timestamp = clock()
    r.entity_types = c.entity_types
    return r


def run_collectors(
    collectors: Sequence[Collector],
    default_timeout_s: float = 90,
    events_since=None,
    clock: Callable = utcnow,
) -> list[CollectionResult]:
    if not collectors:
        return []
    pool = ThreadPoolExecutor(max_workers=len(collectors), thread_name_prefix="collector")
    jobs = []
    for c in collectors:
        ctx = CollectContext(cancel=threading.Event(), events_since=events_since)
        timeout = c.timeout_s or default_timeout_s
        jobs.append((c, ctx, timeout, time.monotonic(), pool.submit(_run_one, c, ctx, clock)))
    results: list[CollectionResult] = []
    for c, ctx, timeout, started, fut in jobs:
        remaining = max(0.05, timeout - (time.monotonic() - started))
        try:
            results.append(fut.result(timeout=remaining))
        except FuturesTimeout:
            ctx.cancel.set()  # cooperative cancel; subprocess collectors enforce their own timeouts
            log.warning("collector %s timed out after %ss", c.name, timeout)
            r = _failed(c, "TIMEOUT", f"No result after {timeout:g}s")
            r.duration_ms = int(timeout * 1000)
            r.timestamp = clock()
            results.append(r)
    pool.shutdown(wait=False, cancel_futures=True)
    return results
