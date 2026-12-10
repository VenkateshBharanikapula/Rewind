"""Chronological timeline (changes + selected Windows events) and the 'What changed?' summary."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from rewind.core.constants import ENTITY_SINGULAR, Severity
from rewind.database.repository import Repository
from rewind.domain.models import Change
from rewind.timeline.grouping import ActivityGroup, group_changes

TIMELINE_EVENT_CATEGORIES = ("boot", "windows_update", "unexpected_shutdown", "display_driver_reset")


@dataclass
class TimelineEntry:
    ts: datetime
    kind: str            # group | change | event
    title: str
    detail: str
    severity: Severity
    category: str
    children: list[Change] = field(default_factory=list)
    group_key: str = ""
    change_id: int | None = None


def _entry(x: ActivityGroup | Change) -> TimelineEntry:
    if isinstance(x, ActivityGroup):
        return TimelineEntry(x.start, "group", f"{x.title.upper()}: {x.subject}", "\n".join(x.lines()),
                             x.severity, x.changes[0].entity_type, x.changes, x.key)
    label = ENTITY_SINGULAR.get(x.entity_type, "change")
    return TimelineEntry(x.occurred_at, "change", f"{label.upper()} {x.change_type.upper()}", x.semantic_text,
                         x.severity, x.entity_type, [x], change_id=x.id)


def build_timeline(
    repo: Repository, start: datetime, end: datetime, min_severity: Severity = Severity.INFO,
    entity_type: str | None = None, text: str | None = None, window_seconds: int = 300,
    include_events: bool = True,
) -> list[TimelineEntry]:
    changes = repo.changes_between(start, end, 0, entity_type=entity_type)
    entries = [_entry(g) for g in group_changes(changes, timedelta(seconds=window_seconds))]
    entries = [e for e in entries if e.severity >= min_severity]
    if include_events and entity_type is None:
        for ev in repo.events_between(start, end, TIMELINE_EVENT_CATEGORIES):
            if ev.category == "boot" and ev.source == "psutil":
                continue  # raw boot marker; the performance-log boot event carries the duration
            sev = Severity.MEDIUM if ev.category in ("unexpected_shutdown", "display_driver_reset") else Severity.INFO
            if sev >= min_severity:
                entries.append(TimelineEntry(ev.ts, "event", ev.category.replace("_", " ").upper(), ev.summary, sev, "event"))
    if text:
        needle = text.lower()
        entries = [e for e in entries if needle in e.title.lower() or needle in e.detail.lower()]
    return sorted(entries, key=lambda e: e.ts)


@dataclass
class WhatChanged:
    since: datetime
    until: datetime
    important: list[TimelineEntry]      # MEDIUM and above, newest first
    low_summaries: list[str]            # e.g. "4 applications updated"
    info_count: int
    total_changes: int
    by_severity: dict[str, int]


def what_changed(repo: Repository, since: datetime, until: datetime, window_seconds: int = 300) -> WhatChanged:
    changes = repo.changes_between(since, until)
    grouped = group_changes(changes, timedelta(seconds=window_seconds))
    important = [_entry(g) for g in grouped if (g.severity if isinstance(g, ActivityGroup) else g.severity) >= Severity.MEDIUM]
    low = Counter()
    info = 0
    for g in grouped:
        members = g.changes if isinstance(g, ActivityGroup) else [g]
        sev = g.severity
        if sev == Severity.LOW:
            for c in members:
                low[(c.entity_type, c.change_type)] += 1
        elif sev == Severity.INFO:
            info += len(members)
    verbs = {"added": "added", "removed": "removed", "modified": "updated"}
    plural = {"application": "applications", "service": "services", "startup": "startup entries",
              "driver": "drivers", "scheduled_task": "scheduled tasks", "network_adapter": "network adapters",
              "network_config": "network settings", "environment": "environment variables",
              "security": "security settings", "os": "OS settings", "hardware": "hardware items",
              "storage_volume": "storage volumes"}
    low_lines = [f"{n} {plural.get(t, t)} {verbs[ct]}" if n != 1 else f"1 {ENTITY_SINGULAR.get(t, t)} {verbs[ct]}"
                 for (t, ct), n in sorted(low.items(), key=lambda kv: -kv[1])]
    sev_counts = Counter(c.severity.name for c in changes)
    important.sort(key=lambda e: (e.severity, e.ts), reverse=True)
    return WhatChanged(since, until, important, low_lines, info, len(changes), dict(sev_counts))
