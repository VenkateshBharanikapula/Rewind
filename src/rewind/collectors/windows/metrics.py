"""Cheap, light-tier collectors: storage volumes + usage, and CPU/memory baselines + boot time."""
from __future__ import annotations

import sys
from datetime import datetime, timezone

from rewind.collectors.base import CollectContext, Collector
from rewind.domain.models import CollectionResult, EventRecord, Item, Metric


class StorageCollector(Collector):
    name = "storage"
    version = "1"
    tier = "light"
    entity_types = ("storage_volume",)
    source = "psutil"
    required = False

    def available(self):
        try:
            import psutil  # noqa: F401
        except ImportError:
            return False, "psutil not installed"
        return True, ""

    def collect(self, ctx: CollectContext) -> CollectionResult:
        import psutil

        r = self.new_result()
        for part in psutil.disk_partitions(all=False):
            if sys.platform == "win32" and "fixed" not in part.opts.lower():
                continue
            try:
                u = psutil.disk_usage(part.mountpoint)
            except OSError:
                r.warnings.append(f"{part.mountpoint}: not ready")
                continue
            label = part.mountpoint.rstrip("\\/") or part.mountpoint
            r.items.append(Item("storage_volume", label, label, {
                "mount": part.mountpoint, "filesystem": part.fstype, "total_gb": round(u.total / 2**30),
            }))
            r.metrics.append(Metric(f"disk_used_gb:{label}", round(u.used / 2**30, 2)))
            r.metrics.append(Metric(f"disk_free_gb:{label}", round(u.free / 2**30, 2)))
        return r


class SystemMetricsCollector(Collector):
    """CPU/memory baselines for correlation plus the current boot time (as a de-duplicated event)."""

    name = "system_metrics"
    version = "1"
    tier = "light"
    entity_types = ()
    source = "psutil"
    required = False

    def available(self):
        try:
            import psutil  # noqa: F401
        except ImportError:
            return False, "psutil not installed"
        return True, ""

    def collect(self, ctx: CollectContext) -> CollectionResult:
        import psutil

        r = self.new_result()
        r.metrics.append(Metric("cpu_usage_pct", psutil.cpu_percent(interval=1.0)))
        r.metrics.append(Metric("mem_used_pct", psutil.virtual_memory().percent))
        r.metrics.append(Metric("process_count", len(psutil.pids())))
        boot = datetime.fromtimestamp(int(psutil.boot_time()), tz=timezone.utc)
        r.events.append(EventRecord(boot, "psutil", 0, "boot", "System started", subject="boot"))
        return r
