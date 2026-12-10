import time
import unittest
from datetime import timedelta

from rewind.core.errors import CollectorFailure
from rewind.domain.models import EventRecord
from rewind.snapshots.engine import SnapshotEngine
from tests.helpers import T0, MockCollector, app, clock, make_repo, service


class SnapshotEngineTests(unittest.TestCase):
    def setUp(self):
        self.repo = make_repo()
        self.apps = MockCollector()
        self.svcs = MockCollector("services", ("service",))
        self.clk = clock()
        self.engine = SnapshotEngine(self.repo, [self.apps, self.svcs], clock=self.clk, timeout_s=5)

    def take(self, minutes, kind="full"):
        self.clk.set(T0 + timedelta(minutes=minutes))
        return self.engine.take(kind)

    def test_first_snapshot_is_a_baseline_without_changes(self):
        self.apps.items = [app("Chrome", "140")]
        out = self.take(0)
        self.assertEqual(out.changes, [])
        self.assertEqual(set(out.baseline_collectors), {"applications", "services"})
        self.assertEqual(out.status, "complete")

    def test_detects_added_modified_removed_with_sentences(self):
        self.apps.items = [app("Chrome", "140"), app("ABC Tool", "5")]
        self.take(0)
        self.apps.items = [app("Chrome", "141"), app("XYZ Cleaner", "2.1")]
        out = self.take(30)
        texts = sorted(c.semantic_text for c in out.changes)
        self.assertEqual(len(texts), 3)
        self.assertTrue(any("Chrome updated from version 140 to version 141" in t for t in texts))
        self.assertTrue(any(t.startswith("Application uninstalled: ABC Tool") for t in texts))
        self.assertTrue(any(t.startswith("Application installed: XYZ Cleaner") for t in texts))
        self.assertTrue(all(c.why for c in out.changes))

    def test_unchanged_entities_do_not_create_new_versions(self):
        self.apps.items = [app("Chrome", "140")]
        for i in range(5):
            self.take(i * 30)
        n = self.repo.conn.execute("SELECT COUNT(*) FROM entity_versions").fetchone()[0]
        self.assertEqual(n, 1)
        members = self.repo.conn.execute("SELECT COUNT(*) FROM snapshot_members").fetchone()[0]
        self.assertEqual(members, 5)  # five snapshots reference the single shared version

    def test_failed_collector_is_recorded_and_never_means_removed(self):
        self.apps.items = [app("Chrome", "140")]
        self.svcs.items = [service("Spooler")]
        self.take(0)
        self.svcs.fail_with = PermissionError("Access denied")
        out = self.take(30)
        self.assertEqual(out.status, "partial")
        self.assertEqual(out.changes, [])
        r = next(r for r in out.results if r.collector == "services")
        self.assertEqual((r.status, r.errors[0].code), ("failed", "ACCESS_DENIED"))
        self.assertTrue(self.repo.entity_present("service", "Spooler"))
        stored = self.repo.collector_results(out.snapshot_id)
        self.assertIn("ACCESS_DENIED", str(stored))
        self.assertEqual(self.repo.get_snapshot(out.snapshot_id)["status"], "partial")

    def test_partial_collector_never_reports_removals(self):
        self.apps.items = [app("Chrome", "140"), app("Other", "1")]
        self.take(0)
        self.apps.items = [app("Chrome", "140")]
        self.apps.status = "partial"
        out = self.take(30)
        self.assertEqual(out.changes, [])
        self.assertTrue(self.repo.entity_present("application", "machine:Other"))

    def test_crashing_collector_does_not_break_snapshot(self):
        self.apps.items = [app("Chrome")]
        self.svcs.fail_with = RuntimeError("boom")
        out = self.take(0)
        self.assertEqual(out.status, "partial")
        self.assertEqual(self.repo.count_by_type().get("application"), 1)

    def test_all_collectors_failing_marks_snapshot_failed(self):
        self.apps.fail_with = CollectorFailure("X", "no")
        self.svcs.fail_with = CollectorFailure("X", "no")
        self.assertEqual(self.take(0).status, "failed")

    def test_state_at_reconstructs_history(self):
        self.apps.items = [app("Chrome", "140")]
        self.take(0)
        self.apps.items = [app("Chrome", "141")]
        self.take(60)
        v = lambda m: self.repo.state_at(T0 + timedelta(minutes=m))[("application", "machine:Chrome")].attrs["version"]
        self.assertEqual((v(10), v(90)), ("140", "141"))

    def test_reinstalled_entity_gets_new_version_and_change(self):
        self.apps.items = [app("Chrome", "140")]
        self.take(0)
        self.apps.items = []
        self.take(30)
        self.apps.items = [app("Chrome", "141")]
        out = self.take(60)
        self.assertEqual(out.changes[0].change_type, "added")
        self.assertEqual(len(self.repo.entity_versions("application", "machine:Chrome")), 2)

    def test_event_log_pins_down_occurrence_time(self):
        self.apps.items = [app("Chrome")]
        self.take(0)
        self.apps.items = [app("Chrome"), app("XYZ Cleaner")]
        original = self.apps.collect

        def with_event(ctx):
            r = original(ctx)
            r.events.append(EventRecord(T0 + timedelta(minutes=12), "MsiInstaller", 11707, "install", "Installed", "XYZ Cleaner"))
            return r
        self.apps.collect = with_event
        out = self.take(30)
        self.assertEqual(out.changes[0].occurred_at, T0 + timedelta(minutes=12))

    def test_light_snapshot_only_runs_light_collectors(self):
        light = MockCollector("network", ("network_config",), tier="light")
        eng = SnapshotEngine(self.repo, [self.apps, light], clock=self.clk, timeout_s=5)
        self.clk.set(T0)
        out = eng.take("light")
        self.assertEqual([r.collector for r in out.results], ["network"])

    def test_event_snapshot_skips_heavy_collectors(self):
        heavy = MockCollector("drivers", ("driver",), heavy=True)
        eng = SnapshotEngine(self.repo, [self.apps, heavy], clock=self.clk, timeout_s=5)
        out = eng.take("event")
        self.assertEqual([r.collector for r in out.results], ["applications"])

    def test_slow_collector_times_out_without_blocking(self):
        slow = MockCollector("slow", ("service",))
        slow.timeout_s = 1
        slow.collect = lambda ctx: (time.sleep(3), slow.new_result())[1]
        eng = SnapshotEngine(self.repo, [self.apps, slow], clock=self.clk, timeout_s=5)
        t0 = time.monotonic()
        out = eng.take("full")
        self.assertLess(time.monotonic() - t0, 2.5)
        self.assertEqual(next(r for r in out.results if r.collector == "slow").errors[0].code, "TIMEOUT")


if __name__ == "__main__":
    unittest.main()
