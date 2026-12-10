"""Boot history: durations over time and the startup-related changes between boots (correlation, not causation)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from statistics import median

from rewind.core.clock import utcnow
from rewind.database.repository import Repository

BOOT_RELATED = ("startup", "service", "driver", "scheduled_task", "os")


@dataclass
class BootPoint:
    when: datetime
    seconds: float


@dataclass
class BootAnalysis:
    points: list[BootPoint]
    latest: BootPoint | None = None
    baseline_seconds: float | None = None       # median of the boots before the latest
    delta_seconds: float | None = None
    slower: bool = False
    related_changes: list = field(default_factory=list)
    message: str = ""


def boot_points(repo: Repository, days: int = 90, now: datetime | None = None) -> list[BootPoint]:
    now = now or utcnow()
    return [BootPoint(t, v) for t, v in repo.metric_series("boot_duration_s", now - timedelta(days=days), now)]


def analyse_boots(repo: Repository, days: int = 90, now: datetime | None = None, threshold: float = 0.20) -> BootAnalysis:
    pts = boot_points(repo, days, now)
    a = BootAnalysis(points=pts)
    if not pts:
        a.message = ("No boot durations recorded yet. Windows records boot time in the Diagnostics-Performance log, which standard user accounts "
                     "cannot read. Run Rewind once as administrator (or add your account to the \"Event Log Readers\" group) after a restart to import it.")
        return a
    a.latest = pts[-1]
    if len(pts) < 2:
        a.message = f"Latest boot took {a.latest.seconds:.0f} s. More boots are needed to see a trend."
        return a
    a.baseline_seconds = median(p.seconds for p in pts[:-1][-7:])
    a.delta_seconds = a.latest.seconds - a.baseline_seconds
    a.slower = a.delta_seconds >= 5 and a.delta_seconds / max(a.baseline_seconds, 1) >= threshold
    prev = pts[-2]
    changes = [c for c in repo.changes_between(prev.when, a.latest.when) if c.entity_type in BOOT_RELATED and c.change_type != "removed"]
    a.related_changes = changes
    if a.slower:
        adds = [c for c in changes if c.entity_type == "startup" and c.change_type == "added"]
        extra = ""
        if adds:
            extra = f" {len(adds)} startup entr{'y was' if len(adds) == 1 else 'ies were'} added since the previous boot."
        elif changes:
            extra = f" {len(changes)} boot-related change(s) were recorded since the previous boot."
        a.message = (f"Boot duration rose from about {a.baseline_seconds:.0f} s to {a.latest.seconds:.0f} s.{extra} "
                     "These changes coincide with the slower boot; Rewind cannot establish that they caused it.")
    else:
        a.message = f"Latest boot took {a.latest.seconds:.0f} s, in line with recent boots ({a.baseline_seconds:.0f} s)."
    return a
