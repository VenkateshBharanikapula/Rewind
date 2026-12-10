import os
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from rewind.config.settings import Settings
from rewind.core.errors import SchemaTooNewError
from rewind.core.timeparse import parse_since, parse_user_datetime
from rewind.database.connection import connect
from rewind.database.migrations import latest_version, migrate
from rewind.domain.models import EventRecord, Metric
from rewind.monitor.worker import Scheduler, SingleInstanceLock
from rewind.search.engine import parse_date_query, search
from rewind.snapshots.engine import SnapshotEngine
from tests.helpers import T0, MockCollector, app, clock, make_repo


class MigrationTests(unittest.TestCase):
    def test_migrate_is_idempotent_and_versioned(self):
        d = tempfile.mkdtemp()
        p = os.path.join(d, "x.db")
        c = connect(p)
        self.assertEqual(migrate(c, p), latest_version())
        self.assertEqual(migrate(c, p), latest_version())

    def test_newer_database_is_refused(self):
        d = tempfile.mkdtemp()
        p = os.path.join(d, "x.db")
        c = connect(p)
        migrate(c, p)
        c.execute("UPDATE meta SET value='999' WHERE key='schema_version'")
        with self.assertRaises(SchemaTooNewError):
            migrate(c, p)


class RetentionTests(unittest.TestCase):
    def test_retention_prunes_detail_but_keeps_major_changes_and_rolls_up_metrics(self):
        repo = make_repo()
        col = MockCollector()
        clk = clock(T0 - timedelta(days=200))
        eng = SnapshotEngine(repo, [col], clock=clk, timeout_s=5)
        col.items = [app("Old", "1")]
        eng.take("full")
        col.items = [app("Old", "2"), app("New", "1")]
        clk.set(T0 - timedelta(days=199))
        out = eng.take("full")
        repo.insert_metrics(T0 - timedelta(days=100), [Metric("cpu_usage_pct", 5)])
        repo.insert_metrics(T0 - timedelta(days=1), [Metric("cpu_usage_pct", 7)])
        repo.insert_events([EventRecord(T0 - timedelta(days=100), "s", 1, "boot", "old boot")])
        self.assertTrue(out.changes)
        res = repo.apply_retention(T0, detailed_days=60, aggregated_days=365, major_days=1825)
        self.assertEqual(res["snapshots_deleted"], 2)
        self.assertEqual(res["metrics_deleted"], 1)
        self.assertEqual(repo.conn.execute("SELECT COUNT(*) FROM system_metrics").fetchone()[0], 1)
        self.assertEqual(repo.conn.execute("SELECT COUNT(*) FROM system_metrics_hourly").fetchone()[0], 1)
        rolled = repo.metric_series("cpu_usage_pct", T0 - timedelta(days=101), T0)
        self.assertEqual([round(v) for _, v in rolled], [5, 7])  # old hourly roll-up + recent raw sample
        # current entities and their open versions survive
        self.assertTrue(repo.entity_present("application", "machine:New"))
        info = repo.db_info()
        self.assertGreater(info["size_bytes"], 0)
        self.assertIsNone(info["oldest_snapshot"])

    def test_settings_roundtrip_and_validation(self):
        p = Path(tempfile.mkdtemp()) / "c.toml"
        s = Settings(theme="dark", light_interval_minutes=3)
        s.save(p)
        loaded = Settings.load(p)
        self.assertEqual((loaded.theme, loaded.light_interval_minutes), ("dark", 3))
        bad = Settings(theme="neon", retention_detailed_days=100, retention_aggregated_days=5).validate()
        self.assertEqual(bad.theme, "system")
        self.assertGreaterEqual(bad.retention_aggregated_days, 100)
        (p).write_text("not toml [[[")
        self.assertEqual(Settings.load(p).theme, "system")


class SchedulerTimeSearchTests(unittest.TestCase):
    def test_scheduler_cadence_and_resume(self):
        s = Scheduler(light_s=600, full_s=2700)
        self.assertEqual(s.due(0), "full")
        s.mark("full", 0)
        self.assertIsNone(s.due(100))
        self.assertEqual(s.due(650), "light")
        s.mark("light", 650)
        self.assertEqual(s.due(700, event_pending=True), "event")
        self.assertEqual(s.due(2800), "full")
        s.mark("full", 2800)
        self.assertEqual(s.due(2800 + 3 * 3600), "full")  # laptop slept: gap triggers a fresh full snapshot

    def test_single_instance_lock(self):
        p = Path(tempfile.mkdtemp()) / "l.lock"
        a, b = SingleInstanceLock(p), SingleInstanceLock(p)
        self.assertTrue(a.acquire())
        self.assertFalse(b.acquire())
        a.release()
        self.assertTrue(b.acquire())
        b.release()

    def test_time_parsing(self):
        from datetime import datetime, timezone
        now = datetime(2026, 8, 16, 12, 0, tzinfo=timezone.utc)
        self.assertEqual(parse_since("7d", now), now - timedelta(days=7))
        self.assertEqual(parse_since("90m", now), now - timedelta(minutes=90))
        with self.assertRaises(ValueError):
            parse_user_datetime("not a time")
        self.assertEqual(parse_user_datetime("2026-08-16T14:00:00Z"), datetime(2026, 8, 16, 14, 0, tzinfo=timezone.utc))

    def test_search_finds_changes_entities_events_and_dates(self):
        repo = make_repo()
        col = MockCollector()
        clk = clock()
        eng = SnapshotEngine(repo, [col], clock=clk, timeout_s=5)
        col.items = [app("Alpha")]
        eng.take("full")
        col.items = [app("Alpha"), app("NVIDIA Driver Pack")]
        clk.set(T0 + timedelta(hours=1))
        eng.take("full")
        repo.insert_events([EventRecord(T0, "x", 1, "windows_update", "Windows Update installed KB1")])
        kinds = {h.kind for h in search(repo, "nvidia")}
        self.assertTrue({"change", "application"} <= kinds)
        self.assertTrue(any(h.kind == "event" for h in search(repo, "update")))
        self.assertTrue(any(h.kind == "snapshot" for h in search(repo, "2026-08-16")))
        self.assertEqual(search(repo, "100%"), [])  # LIKE wildcards are escaped
        self.assertTrue(any("NVIDIA" in h.title for h in search(repo, "installed")))
        self.assertIsNotNone(parse_date_query("August 16", 2026))


if __name__ == "__main__":
    unittest.main()
