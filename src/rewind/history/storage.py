"""Storage and general health history: metric trends over 24h/7d/30d/90d, with the changes that happened in between."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from rewind.core.clock import utcnow
from rewind.database.repository import Repository

RANGES = {"24h": timedelta(hours=24), "7d": timedelta(days=7), "30d": timedelta(days=30), "90d": timedelta(days=90)}

HEALTH_METRICS = [
    ("cpu_usage_pct", "Background CPU usage", "%"),
    ("mem_used_pct", "Memory in use", "%"),
    ("process_count", "Running processes", ""),
    ("boot_duration_s", "Boot duration", " s"),
]


@dataclass
class Series:
    name: str
    label: str
    unit: str
    points: list[tuple[datetime, float]]

    @property
    def first(self):
        return self.points[0][1] if self.points else None

    @property
    def last(self):
        return self.points[-1][1] if self.points else None

    @property
    def delta(self):
        return None if len(self.points) < 2 else self.last - self.first


@dataclass
class StorageReport:
    drive: str
    start_gb: float | None
    end_gb: float | None
    delta_gb: float | None
    free_gb: float | None
    sentence: str
    installed_in_period: list[str] = field(default_factory=list)


def downsample(points: list[tuple[datetime, float]], max_points: int = 160) -> list[tuple[datetime, float]]:
    if len(points) <= max_points:
        return points
    step = len(points) / max_points
    out = []
    for i in range(max_points):
        chunk = points[int(i * step): int((i + 1) * step)] or [points[-1]]
        out.append((chunk[len(chunk) // 2][0], sum(v for _, v in chunk) / len(chunk)))
    return out


def health_series(repo: Repository, range_key: str = "7d", now: datetime | None = None) -> list[Series]:
    now = now or utcnow()
    start = now - RANGES[range_key]
    out = []
    for name, label, unit in HEALTH_METRICS:
        pts = downsample(repo.metric_series(name, start, now))
        out.append(Series(name, label, unit, pts))
    return out


def drives(repo: Repository) -> list[str]:
    return sorted({n.split(":", 1)[1] for n in repo.metric_names("disk_used_gb:")})


def storage_report(repo: Repository, drive: str, range_key: str = "7d", now: datetime | None = None) -> StorageReport:
    now = now or utcnow()
    start = now - RANGES[range_key]
    used = repo.metric_series(f"disk_used_gb:{drive}", start, now)
    free = repo.metric_series(f"disk_free_gb:{drive}", start, now)
    apps = [c.display_name for c in repo.changes_between(start, now) if c.entity_type == "application" and c.change_type == "added"]
    if len(used) < 2:
        return StorageReport(drive, None, None, None, free[-1][1] if free else None,
                             "Not enough storage history yet; Rewind records disk usage with every snapshot.", apps)
    a, b = used[0][1], used[-1][1]
    d = b - a
    word = {"24h": "since yesterday", "7d": "since last week", "30d": "over the last 30 days", "90d": "over the last 90 days"}[range_key]
    if abs(d) < 0.5:
        sentence = f"{drive} usage is steady at {b:.0f} GB {word}."
    else:
        sentence = f"Storage on {drive} {'increased' if d > 0 else 'decreased'} by {abs(d):.0f} GB {word} ({a:.0f} GB → {b:.0f} GB)."
        if d > 0 and apps:
            sentence += f" Applications installed in this period: {', '.join(apps[:5])}."
    return StorageReport(drive, a, b, d, free[-1][1] if free else None, sentence, apps)
