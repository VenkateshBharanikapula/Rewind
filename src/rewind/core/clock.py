"""UTC time helpers. All stored timestamps are UTC ISO-8601 with microseconds."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

UTC = timezone.utc
_FMT = "%Y-%m-%dT%H:%M:%S.%fZ"


def utcnow() -> datetime:
    return datetime.now(UTC)


def ensure_utc(dt: datetime) -> datetime:
    return dt.astimezone(UTC)  # naive datetimes are treated as local time


def iso(dt: datetime) -> str:
    return ensure_utc(dt).strftime(_FMT)


def parse_iso(text: str) -> datetime:
    text = text.strip()
    for fmt in (_FMT, "%Y-%m-%dT%H:%M:%SZ"):
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=UTC)
        except ValueError:
            continue
    return ensure_utc(datetime.fromisoformat(text.replace("Z", "+00:00")))


def to_local(dt: datetime) -> datetime:
    return ensure_utc(dt).astimezone()


def fmt_local(dt: "datetime | str | None", fmt: str = "%Y-%m-%d %H:%M") -> str:
    if dt is None:
        return "-"
    if isinstance(dt, str):
        dt = parse_iso(dt)
    return to_local(dt).strftime(fmt)


def human_delta(delta: timedelta) -> str:
    secs = int(abs(delta.total_seconds()))
    if secs < 90:
        return f"{secs} second{'s' if secs != 1 else ''}"
    mins = secs // 60
    if mins < 90:
        return f"{mins} minute{'s' if mins != 1 else ''}"
    hours = round(secs / 3600, 1)
    if hours < 48:
        return f"{hours:g} hours"
    days = round(secs / 86400, 1)
    return f"{days:g} days"


class ManualClock:
    """Injectable clock for tests and simulation."""

    def __init__(self, start: datetime):
        self._now = ensure_utc(start)

    def __call__(self) -> datetime:
        return self._now

    def set(self, dt: datetime) -> None:
        self._now = ensure_utc(dt)

    def advance(self, **kwargs) -> datetime:
        self._now = self._now + timedelta(**kwargs)
        return self._now
