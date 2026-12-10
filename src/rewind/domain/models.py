"""Plain data models shared by every layer. No Windows types, no database types."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from rewind.core.constants import Severity


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str, ensure_ascii=False)


def content_hash(attrs: dict) -> str:
    return hashlib.sha256(canonical_json(attrs).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Item:
    """One normalized observation of a system entity."""

    entity_type: str
    natural_key: str
    display_name: str
    attrs: dict = field(default_factory=dict)


@dataclass
class Metric:
    name: str
    value: float
    ts: datetime | None = None


@dataclass
class EventRecord:
    ts: datetime
    source: str
    event_id: int
    category: str
    summary: str
    subject: str = ""
    raw_ref: str = ""


@dataclass
class CollectorError:
    code: str
    message: str


@dataclass
class CollectionResult:
    collector: str
    version: str
    status: str  # ok | partial | failed | skipped
    timestamp: datetime | None = None
    duration_ms: int = 0
    items: list[Item] = field(default_factory=list)
    metrics: list[Metric] = field(default_factory=list)
    events: list[EventRecord] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[CollectorError] = field(default_factory=list)
    source: str = ""
    entity_types: tuple[str, ...] = ()


@dataclass
class FieldChange:
    field: str
    old: Any
    new: Any


@dataclass
class Change:
    entity_type: str
    entity_key: str
    display_name: str
    change_type: str  # added | removed | modified
    field_changes: list[FieldChange] = field(default_factory=list)
    before: dict | None = None
    after: dict | None = None
    occurred_at: datetime | None = None
    detected_at: datetime | None = None
    semantic_text: str = ""
    severity: Severity = Severity.INFO
    score: int = 0
    why: str = ""
    factors: list[tuple[str, int]] = field(default_factory=list)
    id: int | None = None
    snapshot_id: int | None = None

    @property
    def attrs(self) -> dict:
        """Most relevant attribute dict (after state if present, else before)."""
        return self.after if self.after is not None else (self.before or {})


@dataclass
class StateEntry:
    display_name: str
    attrs: dict
