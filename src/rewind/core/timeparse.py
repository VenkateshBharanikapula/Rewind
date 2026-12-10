"""Parsing of user-supplied times and ranges (CLI and UI)."""
from __future__ import annotations

import re
from datetime import datetime, timedelta

from rewind.core.clock import UTC, ensure_utc, parse_iso, utcnow

_REL = re.compile(r"^\s*(\d+)\s*([mhdw])\s*$", re.I)
_UNITS = {"m": "minutes", "h": "hours", "d": "days", "w": "weeks"}


def parse_since(text: str, now: datetime | None = None) -> datetime:
    """'7d', '24h', '30m', '2w', 'today', 'yesterday' or a date -> UTC datetime."""
    now = ensure_utc(now or utcnow())
    text = (text or "").strip().lower()
    m = _REL.match(text)
    if m:
        return now - timedelta(**{_UNITS[m.group(2).lower()]: int(m.group(1))})
    if text in ("today", ""):
        local = now.astimezone()
        return local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(UTC)
    if text == "yesterday":
        local = now.astimezone() - timedelta(days=1)
        return local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(UTC)
    return parse_user_datetime(text, now)


def parse_user_datetime(text: str, now: datetime | None = None) -> datetime:
    """Accept 'YYYY-MM-DD HH:MM' / 'HH:MM' (local time) or ISO-8601 with Z/offset."""
    now = ensure_utc(now or utcnow())
    text = text.strip()
    if re.fullmatch(r"\d{1,2}:\d{2}", text):
        hh, mm = (int(x) for x in text.split(":"))
        local = now.astimezone().replace(hour=hh, minute=mm, second=0, microsecond=0)
        return local.astimezone(UTC)
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt).astimezone(UTC)  # naive == local
        except ValueError:
            continue
    try:
        return parse_iso(text)
    except ValueError as exc:
        raise ValueError(f"cannot understand time {text!r}") from exc
