"""Shared test helpers: temp database, mock collectors, fixed clock."""
from __future__ import annotations

import os
import tempfile
from datetime import datetime, timezone

from rewind.collectors.base import CollectContext, Collector
from rewind.core.clock import ManualClock
from rewind.database.connection import connect
from rewind.database.migrations import migrate
from rewind.database.repository import Repository
from rewind.domain.models import Item

T0 = datetime(2026, 8, 16, 13, 0, tzinfo=timezone.utc)


def make_repo() -> Repository:
    d = tempfile.mkdtemp(prefix="rewind-test-")
    path = os.path.join(d, "t.db")
    conn = connect(path)
    migrate(conn, path)
    return Repository(conn, path)


class MockCollector(Collector):
    """Returns whatever `items` currently holds; can be told to fail."""

    def __init__(self, name="applications", types=("application",), tier="full", heavy=False, required=True):
        self.name, self.entity_types, self.tier, self.heavy, self.required = name, types, tier, heavy, required
        self.source = "mock"
        self.items: list[Item] = []
        self.fail_with: Exception | None = None
        self.status = "ok"
        self.warnings: list[str] = []

    def collect(self, ctx: CollectContext):
        if self.fail_with:
            raise self.fail_with
        r = self.new_result(self.status)
        r.items = list(self.items)
        r.warnings = list(self.warnings)
        return r


def app(name, version="1.0", key=None, publisher="Acme") -> Item:
    return Item("application", key or f"machine:{name}", name, {"name": name, "version": version, "publisher": publisher})


def service(name, start="manual", exe=r"C:\Program Files\Acme\svc.exe") -> Item:
    return Item("service", name, name, {"name": name, "start_type": start, "executable": exe, "run_as": "LocalSystem"})


def clock(start=T0) -> ManualClock:
    return ManualClock(start)
