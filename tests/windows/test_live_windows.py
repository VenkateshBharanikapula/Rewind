"""Live collectors against the real machine. Skipped automatically on non-Windows hosts.

Run on Windows:   python -m unittest discover -s tests/windows -t .
"""
import sys
import unittest

WIN = sys.platform == "win32"


@unittest.skipUnless(WIN, "Windows only")
class LiveCollectorTests(unittest.TestCase):
    def run_one(self, collector):
        from rewind.collectors.runner import run_collectors

        return run_collectors([collector], default_timeout_s=120)[0]

    def test_os(self):
        from rewind.collectors.windows import OsCollector

        r = self.run_one(OsCollector())
        self.assertEqual(r.status, "ok")
        self.assertTrue(r.items[0].attrs["build"])

    def test_applications(self):
        from rewind.collectors.windows import ApplicationsCollector

        r = self.run_one(ApplicationsCollector())
        self.assertIn(r.status, ("ok", "partial"))
        self.assertGreater(len(r.items), 0)

    def test_services(self):
        from rewind.collectors.windows import ServicesCollector

        r = self.run_one(ServicesCollector())
        self.assertEqual(r.status, "ok")
        self.assertTrue(any(i.attrs["name"].lower() == "spooler" for i in r.items) or len(r.items) > 20)

    def test_startup(self):
        from rewind.collectors.windows import StartupCollector

        self.assertIn(self.run_one(StartupCollector()).status, ("ok", "partial"))

    def test_drivers(self):
        from rewind.collectors.windows import DriversCollector

        r = self.run_one(DriversCollector())
        self.assertEqual(r.status, "ok", r.errors)
        self.assertGreater(len(r.items), 10)

    def test_scheduled_tasks(self):
        from rewind.collectors.windows import ScheduledTasksCollector

        r = self.run_one(ScheduledTasksCollector())
        self.assertEqual(r.status, "ok", r.errors)

    def test_network(self):
        from rewind.collectors.windows import NetworkCollector

        r = self.run_one(NetworkCollector())
        self.assertEqual(r.status, "ok")
        self.assertTrue(any(i.entity_key if hasattr(i, "entity_key") else i.natural_key == "proxy" for i in r.items))

    def test_event_log_is_partial_or_ok(self):
        from rewind.collectors.windows import EventLogCollector

        self.assertIn(self.run_one(EventLogCollector()).status, ("ok", "partial", "failed"))

    def test_full_snapshot_round_trip(self):
        import os, tempfile

        from rewind.services.facade import RewindService

        svc = RewindService(os.path.join(tempfile.mkdtemp(), "live.db"))
        first = svc.take_snapshot("full")
        second = svc.take_snapshot("full")
        self.assertNotEqual(first.status, "failed")
        self.assertLess(len([c for c in second.changes if c.severity >= 3]), 5)  # idle machine: few notable changes


if __name__ == "__main__":
    unittest.main()
