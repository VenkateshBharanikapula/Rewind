"""Collector contract. Every collector returns a CollectionResult and is independently testable."""
from __future__ import annotations

import threading
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime

from rewind.domain.models import CollectionResult


@dataclass
class CollectContext:
    cancel: threading.Event = field(default_factory=threading.Event)
    events_since: datetime | None = None  # for event-log collectors

    def check_cancelled(self) -> None:
        if self.cancel.is_set():
            raise TimeoutError("collection cancelled")


class Collector(ABC):
    name: str = "collector"
    version: str = "1"
    tier: str = "full"            # light | full
    heavy: bool = False           # heavy collectors are skipped for event-triggered snapshots
    required: bool = True         # required collectors decide complete vs partial
    entity_types: tuple[str, ...] = ()
    source: str = ""
    timeout_s: int | None = None  # overrides the global timeout

    def available(self) -> tuple[bool, str]:
        return True, ""

    @abstractmethod
    def collect(self, ctx: CollectContext) -> CollectionResult:
        """Return a CollectionResult. May raise; the runner converts exceptions to FAILED results."""

    # convenience for implementations
    def new_result(self, status: str = "ok") -> CollectionResult:
        return CollectionResult(
            collector=self.name, version=self.version, status=status,
            source=self.source, entity_types=self.entity_types,
        )
