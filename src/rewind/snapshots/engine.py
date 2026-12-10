"""Snapshot engine: run collectors, persist versioned state, detect and score changes."""
from __future__ import annotations

import logging
import socket
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Sequence

from rewind.collectors.base import Collector
from rewind.collectors.runner import run_collectors
from rewind.core.clock import parse_iso, utcnow
from rewind.database.connection import transaction
from rewind.database.repository import Repository
from rewind.diff.engine import compute_changes
from rewind.domain.models import Change, CollectionResult, EventRecord, StateEntry
from rewind.significance.engine import assess_all

log = logging.getLogger("rewind.snapshots")

KINDS = ("light", "full", "event")


@dataclass
class SnapshotOutcome:
    snapshot_id: int
    kind: str
    status: str
    started_at: datetime
    duration_ms: int
    results: list[CollectionResult] = field(default_factory=list)
    changes: list[Change] = field(default_factory=list)
    baseline_collectors: list[str] = field(default_factory=list)


def select_collectors(collectors: Sequence[Collector], kind: str) -> list[Collector]:
    if kind == "light":
        return [c for c in collectors if c.tier == "light"]
    if kind == "event":
        return [c for c in collectors if not c.heavy]
    if kind == "full":
        return list(collectors)
    raise ValueError(f"unknown snapshot kind {kind!r}")


def refine_occurrence(changes: list[Change], events: Sequence[EventRecord], not_before: datetime | None) -> None:
    """Use Windows events to pin down *when* something happened, instead of when we noticed."""
    install_cats = {"application": ("install", "uninstall"), "service": ("service_install",)}
    for c in changes:
        cats = install_cats.get(c.entity_type)
        if not cats or c.change_type not in ("added", "removed"):
            continue
        want = c.display_name.lower()
        names = {want, c.entity_key.lower()}
        if c.entity_type == "application" and c.after:
            names.add(str(c.after.get("name", "")).lower())
        for ev in sorted(events, key=lambda e: e.ts):
            if ev.category in cats and ev.subject and ev.subject.lower() in names:
                if not_before is None or ev.ts >= not_before:
                    c.occurred_at = ev.ts
                    break


class SnapshotEngine:
    def __init__(
        self,
        repo: Repository,
        collectors: Sequence[Collector],
        clock: Callable[[], datetime] = utcnow,
        timeout_s: float = 90,
        system_id: str | None = None,
    ):
        self.repo = repo
        self.collectors = list(collectors)
        self.clock = clock
        self.timeout_s = timeout_s
        self.system_id = system_id or socket.gethostname()

    # ----------------------------------------------------------------- public
    def take(self, kind: str = "full", trigger: str = "scheduled") -> SnapshotOutcome:
        started = self.clock()
        t0 = time.monotonic()
        chosen = select_collectors(self.collectors, kind)
        since_raw = self.repo.get_meta("events_last_ts")
        events_since = parse_iso(since_raw) if since_raw else None
        results = run_collectors(chosen, self.timeout_s, events_since=events_since, clock=self.clock)
        status = self._overall_status(chosen, results)
        duration_ms = int((time.monotonic() - t0) * 1000)

        with transaction(self.repo.conn):
            sid = self.repo.create_snapshot(kind, started, self.system_id, trigger)
            prev = self.repo.latest_snapshot(statuses=("complete", "partial"))
            prev_sid = prev["id"] if prev and prev["id"] != sid else None
            prev_ts = parse_iso(prev["started_at"]) if prev else None
            outcome = SnapshotOutcome(sid, kind, status, started, duration_ms, results)
            all_events: list[EventRecord] = []
            for r in results:
                all_events.extend(r.events)
            for r in results:
                outcome.changes.extend(self._persist(sid, started, r, outcome))
            refine_occurrence(outcome.changes, all_events, prev_ts)
            assess_all(outcome.changes)
            self.repo.insert_changes(sid, prev_sid, outcome.changes, started)
            for r in results:
                if r.metrics:
                    self.repo.insert_metrics(started, r.metrics)
            if all_events:
                self.repo.insert_events(all_events)
                newest = max(e.ts for e in all_events)
                old = self.repo.get_meta("events_last_ts")
                if not old or newest > parse_iso(old):
                    self.repo.set_meta("events_last_ts", newest.strftime("%Y-%m-%dT%H:%M:%S.%fZ"))
            summary = self.repo.count_by_type()
            self.repo.finish_snapshot(sid, self.clock(), duration_ms, status, summary)
        log.info("snapshot %s (%s) %s: %d changes", sid, kind, status, len(outcome.changes),
                 extra={"ctx": {"snapshot": sid, "ms": duration_ms}})
        return outcome

    # ---------------------------------------------------------------- helpers
    @staticmethod
    def _overall_status(chosen: Sequence[Collector], results: list[CollectionResult]) -> str:
        by_name = {r.collector: r for r in results}
        required = [c for c in chosen if c.required]
        runnable = [r for r in results if r.status != "skipped"]
        if results and not runnable:
            return "failed"
        if runnable and all(r.status == "failed" for r in runnable):
            return "failed"
        # Only REQUIRED collectors decide complete vs partial. An optional collector that is limited (e.g. the Event Log on a
        # standard user account) is reported per-collector but must not make every snapshot look degraded.
        bad = [c for c in required if by_name.get(c.name) and by_name[c.name].status in ("failed", "partial")]
        return "partial" if bad else "complete"

    def _persist(self, sid: int, ts: datetime, r: CollectionResult, outcome: SnapshotOutcome) -> list[Change]:
        repo = self.repo
        established = repo.has_prior_ok(r.collector)   # must be read before this result is stored
        repo.add_collector_result(sid, r)
        if r.status not in ("ok", "partial") or not r.entity_types:
            return []
        types = list(r.entity_types)
        before = repo.current_state(types)
        after = {(i.entity_type, i.natural_key): StateEntry(i.display_name, i.attrs) for i in r.items}
        changes: list[Change] = []
        if established:
            changes = compute_changes(
                before, after, removals_for=types if r.status == "ok" else [], when=ts
            )
        else:
            outcome.baseline_collectors.append(r.collector)
        repo.apply_items(sid, ts, types, r.items, allow_removals=(r.status == "ok"))
        for c in changes:
            c.snapshot_id = sid
        return changes
