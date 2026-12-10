"""RewindService: the single read/write entry point used by the CLI, the GUI and the tray.

UI code never touches collectors, SQL or Windows APIs directly; it calls this facade.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Sequence

from rewind.collectors.base import Collector
from rewind.config.settings import Settings
from rewind.core import paths
from rewind.core.clock import parse_iso, utcnow
from rewind.core.clock import iso as iso_ts
from rewind.core.constants import Severity
from rewind.core.errors import NotFoundError
from rewind.core.timeparse import parse_since
from rewind.correlation.engine import ProblemSpec
from rewind.database.connection import connect
from rewind.database.migrations import migrate
from rewind.database.repository import Repository
from rewind.diff.engine import compute_changes, count_by_type
from rewind.incidents.investigation import (
    BeforeAfter, InvestigationResult, run_investigation, save_investigation,
)
from rewind.reports.builder import build_report
from rewind.reports.exporters import write_report
from rewind.search.engine import SearchHit, search
from rewind.significance.engine import assess_all
from rewind.snapshots.engine import SnapshotEngine, SnapshotOutcome
from rewind.timeline.engine import TimelineEntry, WhatChanged, build_timeline, what_changed


@dataclass
class SnapshotCompare:
    a: dict
    b: dict
    types: list[str]
    result: BeforeAfter


class RewindService:
    def __init__(self, db_file: "Path | str | None" = None, settings: Settings | None = None,
                 simulation: bool = False, collectors: Sequence[Collector] | None = None, registry=None,
                 busy_ms: int = 8000):
        self._registry = registry
        self.settings = settings or Settings.load()
        self.db_file = Path(db_file) if db_file else paths.db_path(simulation)
        self._simulation = simulation
        self.conn = connect(self.db_file, busy_ms=busy_ms)
        migrate(self.conn, self.db_file)
        self.repo = Repository(self.conn, self.db_file)
        self._collectors = list(collectors) if collectors is not None else None

    # ------------------------------------------------------------ plumbing
    @property
    def collectors(self) -> list[Collector]:
        if self._collectors is None:
            from rewind.collectors.windows import default_collectors

            self._collectors = default_collectors(self.settings.event_log_enabled)
        out = list(self._collectors)
        if not self.settings.performance_logs:  # "Performance Logs" off: stop recording CPU/memory baselines
            out = [c for c in out if c.name not in ("system_metrics", "processes")]
        if not self.settings.event_log_enabled:
            out = [c for c in out if c.name != "event_log"]
        return out

    def clone(self, busy_ms: int = 3000) -> "RewindService":
        """A service with its own SQLite connection for use on ANOTHER thread (settings/collectors are shared, read-only)."""
        return RewindService(self.db_file, self.settings, self._simulation, self._collectors, self._registry, busy_ms)

    def collector_types(self) -> dict[str, tuple[str, ...]]:
        return {c.name: c.entity_types for c in self.collectors}

    def close(self) -> None:
        self.conn.close()

    @property
    def is_simulation(self) -> bool:
        return self.repo.get_meta("simulation") == "1"

    # ------------------------------------------------------------ snapshots
    def take_snapshot(self, kind: str = "full", trigger: str = "manual") -> SnapshotOutcome:
        engine = SnapshotEngine(self.repo, self.collectors, timeout_s=self.settings.collector_timeout_seconds)
        return engine.take(kind, trigger)

    def snapshots(self, limit: int = 50) -> list[dict]:
        return self.repo.list_snapshots(limit)

    def snapshot_detail(self, sid: int) -> dict:
        snap = self.repo.get_snapshot(sid)
        if not snap:
            raise NotFoundError(f"snapshot {sid} not found")
        snap["collectors"] = self.repo.collector_results(sid)
        return snap

    def snapshot_state(self, sid: int) -> dict[str, list[dict]]:
        """Browse historical machine state as it was at a snapshot (grouped by entity type)."""
        snap = self.repo.get_snapshot(sid)
        if not snap:
            raise NotFoundError(f"snapshot {sid} not found")
        state = self.repo.state_at(parse_iso(snap["started_at"]))
        out: dict[str, list[dict]] = {}
        for (etype, key), entry in sorted(state.items(), key=lambda kv: (kv[0][0], kv[1].display_name.lower())):
            out.setdefault(etype, []).append({"key": key, "name": entry.display_name, "attrs": entry.attrs})
        return out

    def compare_snapshots(self, a_id: int, b_id: int) -> SnapshotCompare:
        a, b = self.repo.get_snapshot(a_id), self.repo.get_snapshot(b_id)
        if not a or not b:
            raise NotFoundError("snapshot not found")
        if a["started_at"] > b["started_at"]:
            a, b = b, a
        ct = self.collector_types()
        types = self.repo.ok_entity_types(a["id"], ct) & self.repo.ok_entity_types(b["id"], ct)
        if not ct:  # no collector metadata (e.g. read-only viewing): fall back to every type
            types = {t for t, _ in self.repo.state_at(parse_iso(b["started_at"]))}
        ta, tb = parse_iso(a["started_at"]), parse_iso(b["started_at"])
        sa, sb = self.repo.state_at(ta, types), self.repo.state_at(tb, types)
        changes = assess_all(compute_changes(sa, sb, when=tb))
        return SnapshotCompare(a, b, sorted(types), BeforeAfter(ta, tb, count_by_type(sa), count_by_type(sb), changes))

    # -------------------------------------------------------------- queries
    def what_changed(self, since: "str | datetime" = "today") -> WhatChanged:
        start = parse_since(since) if isinstance(since, str) else since
        return what_changed(self.repo, start, utcnow() + timedelta(minutes=1), self.settings.grouping_window_seconds)

    def timeline(self, since: "str | datetime" = "7d", until: datetime | None = None,
                 min_severity: Severity = Severity.INFO, entity_type: str | None = None,
                 text: str | None = None) -> list[TimelineEntry]:
        start = parse_since(since) if isinstance(since, str) else since
        return build_timeline(self.repo, start, until or utcnow() + timedelta(minutes=1), min_severity,
                              entity_type, text, self.settings.grouping_window_seconds)

    def changes(self, since: "str | datetime" = "7d", min_severity: Severity = Severity.INFO):
        start = parse_since(since) if isinstance(since, str) else since
        return self.repo.changes_between(start, utcnow() + timedelta(minutes=1), int(min_severity))

    def entities(self, etype: str, include_removed: bool = False) -> list[dict]:
        return self.repo.list_entities(etype, include_removed)

    def entity_history(self, etype: str, key: str) -> dict:
        return {"versions": self.repo.entity_versions(etype, key), "changes": self.repo.changes_for_entity(etype, key)}

    def related_changes(self, around: datetime, minutes: int = 30):
        d = timedelta(minutes=minutes)
        return self.repo.changes_between(around - d, around + d)

    def metric_series(self, name: str, since: "str | datetime" = "7d"):
        start = parse_since(since) if isinstance(since, str) else since
        return self.repo.metric_series(name, start, utcnow())

    def boot_history(self, limit: int = 30) -> list[tuple[datetime, float]]:
        rows = self.repo.metric_series("boot_duration_s", utcnow() - timedelta(days=365), utcnow())
        return rows[-limit:]

    def search(self, query: str) -> list[SearchHit]:
        return search(self.repo, query)

    # --------------------------------------------------------------- status
    def status(self) -> dict:
        now = utcnow()
        last_full = self.repo.latest_snapshot(("full",), ("complete", "partial"))
        last_any = self.repo.latest_snapshot(None, ("complete", "partial", "failed"))
        midnight = parse_since("today", now)
        today = self.repo.changes_between(midnight, now + timedelta(minutes=1))
        hb = self.repo.get_meta("monitor_heartbeat")
        monitoring = bool(hb) and (now - parse_iso(hb)) < timedelta(minutes=max(3, self.settings.light_interval_minutes * 2))
        sig = [c for c in today if c.severity >= Severity.MEDIUM]
        return {
            "monitoring": monitoring,
            "last_heartbeat": hb,
            "last_full_snapshot": last_full["started_at"] if last_full else None,
            "last_full_status": last_full["status"] if last_full else None,
            "last_snapshot": last_any["started_at"] if last_any else None,
            "changes_today": len(today),
            "significant_today": len(sig),
            "new_applications_today": sum(1 for c in today if c.entity_type == "application" and c.change_type == "added"),
            "configuration_changes_today": sum(1 for c in today if c.entity_type in ("network_config", "security", "environment", "os")),
            "recent_important": sorted(sig, key=lambda c: c.occurred_at, reverse=True)[:8],
            "simulation": self.is_simulation,
            "snapshot_count": len(self.repo.list_snapshots(1)),
        }

    # ------------------------------------------------------- investigations
    def investigate(self, kind: str, when: datetime, lookback_minutes: int = 120, save: bool = True) -> InvestigationResult:
        spec = ProblemSpec(kind, when, lookback_minutes)
        res = run_investigation(self.repo, spec, utcnow(), self.settings.grouping_window_seconds)
        if save:
            save_investigation(self.repo, res)
        return res

    def export_report(self, result: InvestigationResult, fmt: str, path: "Path | None" = None) -> Path:
        report = build_report(result)
        if path is None:
            stamp = utcnow().strftime("%Y%m%d-%H%M%S")
            path = paths.reports_dir() / f"rewind-report-{stamp}.{fmt.lower()}"
        out = write_report(report, fmt, Path(path))
        self.repo.add_report(utcnow(), result.id, fmt.lower(), str(out))
        return out

    def reports(self) -> list[dict]:
        return self.repo.list_reports()

    # --------------------------------------------------- hub / review state
    def reviewed_up_to(self) -> int:
        return int(self.repo.get_meta("reviewed_change_id", "0") or 0)

    def unreviewed_count(self, min_severity: Severity = Severity.MEDIUM) -> int:
        return self.repo.scalar("SELECT COUNT(*) FROM changes WHERE id > ? AND severity >= ?",
                                (self.reviewed_up_to(), int(min_severity)))

    def mark_reviewed(self) -> None:
        self.repo.set_meta("reviewed_change_id", str(self.repo.scalar("SELECT COALESCE(MAX(id),0) FROM changes")))

    def delete_investigation(self, iid: int) -> None:
        self.repo.delete_investigation(iid)

    def delete_report_record(self, rid: int) -> None:
        self.repo.delete_report(rid)

    def hub_stats(self) -> dict[str, tuple[str, str]]:
        """Live numbers for the History hub cards: key -> (big value, caption)."""
        r = self.repo
        now = utcnow()
        week = iso_ts(now - timedelta(days=7))
        counts = r.count_by_type()
        last_cpu = r.metric_series("cpu_usage_pct", now - timedelta(hours=24), now)
        boots = r.metric_series("boot_duration_s", now - timedelta(days=365), now)
        important = r.scalar("SELECT COUNT(*) FROM changes WHERE occurred_at >= ? AND severity >= 2", (iso_ts(parse_since("today")),))
        return {
            "whatchanged": (str(important), "important changes today"),
            "timeline": (str(r.scalar("SELECT COUNT(*) FROM changes WHERE occurred_at >= ?", (week,))), "events in 7 days"),
            "investigate": (str(r.scalar("SELECT COUNT(*) FROM investigations")), "saved investigations"),
            "health": (f"{last_cpu[-1][1]:.0f}%" if last_cpu else "--", "background CPU (latest)"),
            "boot": (f"{boots[-1][1]:.0f} s" if boots else "--", "last boot time"),
            "software": (str(counts.get("application", 0)), "applications tracked"),
            "services": (str(counts.get("service", 0)), "services tracked"),
            "startup": (str(counts.get("startup", 0)), "startup entries"),
            "drivers": (str(counts.get("driver", 0)), "drivers tracked"),
            "netconfig": (str(counts.get("network_adapter", 0)), "network adapters"),
            "security": (str(counts.get("security", 0)), "security settings watched"),
            "snapshots": (str(r.scalar("SELECT COUNT(*) FROM snapshots")), "snapshots stored"),
            "reports": (str(r.scalar("SELECT COUNT(*) FROM reports")), "reports exported"),
        }

    # ------------------------------------------------------- history views
    def boot_analysis(self, days: int = 90):
        from rewind.history.boot import analyse_boots

        return analyse_boots(self.repo, days)

    def health_series(self, range_key: str = "7d"):
        from rewind.history.storage import health_series

        return health_series(self.repo, range_key)

    def storage_drives(self) -> list[str]:
        from rewind.history.storage import drives

        return drives(self.repo)

    def storage_report(self, drive: str, range_key: str = "7d"):
        from rewind.history.storage import storage_report

        return storage_report(self.repo, drive, range_key)

    # ------------------------------------------------- optional safe actions
    def registry(self):
        if self._registry is None:
            from rewind.windows.registry import WinRegistry

            self._registry = WinRegistry()  # raises on non-Windows
        return self._registry

    def plan_startup(self, entity_key: str, enable: bool):
        from rewind.actions.startup import plan_startup_change
        from rewind.windows.privileges import is_admin

        return plan_startup_change(self.repo, entity_key, enable, self.registry(), is_admin())

    def apply_startup(self, plan) -> int:
        """Apply a confirmed plan, then take a snapshot so the change appears on the timeline."""
        from rewind.actions.startup import apply_plan

        aid = apply_plan(self.repo, self.registry(), self.registry(), plan)
        self._snapshot_quietly()
        return aid

    def undo_action(self, action_id: int) -> None:
        from rewind.actions.startup import undo_action

        undo_action(self.repo, self.registry(), self.registry(), action_id)
        self._snapshot_quietly()

    def actions(self, limit: int = 50) -> list[dict]:
        from rewind.actions.startup import list_actions

        return list_actions(self.repo, limit)

    def _snapshot_quietly(self) -> None:
        try:
            self.take_snapshot("event", "action")
        except Exception:  # the action itself already succeeded
            pass

    # ------------------------------------------------------------ monitor
    def monitor_running(self) -> bool:
        hb = self.repo.get_meta("monitor_heartbeat")
        return bool(hb) and (utcnow() - parse_iso(hb)) < timedelta(minutes=max(3, self.settings.light_interval_minutes * 2))

    def autostart_enabled(self) -> bool:
        from rewind.windows import autostart

        try:
            return autostart.is_enabled(self.registry())
        except Exception:
            return False

    def set_autostart(self, on: bool) -> None:
        from rewind.windows import autostart

        (autostart.enable(self.registry(), self.registry()) if on else autostart.disable(self.registry()))

    def start_monitor(self) -> int:
        from rewind.windows import autostart

        return autostart.start_detached()

    def doctor(self):
        from rewind.diagnostics.doctor import run_doctor

        return run_doctor(self.collectors, self, self.settings.collector_timeout_seconds)

    # ------------------------------------------------------------- database
    def db_info(self) -> dict:
        return self.repo.db_info()

    def run_retention(self) -> dict:
        s = self.settings
        return self.repo.apply_retention(utcnow(), s.retention_detailed_days, s.retention_aggregated_days, s.retention_major_days)

    def vacuum(self) -> None:
        self.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        self.conn.execute("VACUUM")
