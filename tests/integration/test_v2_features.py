import os
import tempfile
import unittest
from datetime import timedelta

from rewind.actions.startup import ActionError, approved_blob, apply_plan, list_actions, plan_startup_change, target_for, undo_action
from rewind.collectors.windows.processes import top_processes
from rewind.collectors.windows.startup import APPROVED, StartupCollector
from rewind.diagnostics.doctor import format_doctor, run_doctor
from rewind.domain.models import Metric
from rewind.history.boot import analyse_boots
from rewind.history.storage import downsample, health_series, storage_report
from rewind.simulation.scenarios import default_base, demo_problem_time, run_scenario
from rewind.snapshots.engine import SnapshotEngine
from rewind.windows import autostart
from rewind.windows.registry import InMemoryRegistry
from tests.helpers import T0, MockCollector, clock, make_repo

RUN = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run"


def startup_repo(reg):
    repo = make_repo()
    col = StartupCollector(reg, folders=[])
    clk = clock()
    eng = SnapshotEngine(repo, [col], clock=clk, timeout_s=5)
    eng.take("full")
    return repo


class SafeActionTests(unittest.TestCase):
    def setUp(self):
        self.reg = InMemoryRegistry()
        self.reg.set("HKCU", RUN, Discord='"C:\\D\\u.exe" --start')
        self.reg.set("HKLM", RUN, Machine="C:\\M\\m.exe")
        self.repo = startup_repo(self.reg)

    def key(self, name):
        return next(e["key"] for e in self.repo.list_entities("startup") if e["name"] == name)

    def test_plan_describes_exact_change_and_nothing_is_written(self):
        plan = plan_startup_change(self.repo, self.key("Discord"), False, self.reg, is_admin=False)
        self.assertEqual((plan.current_state, plan.new_state, plan.hive), ("enabled", "disabled", "HKCU"))
        self.assertIn("Nothing is deleted", " ".join(plan.summary))
        self.assertIsNone(plan.blocked_reason)
        self.assertNotIn("Discord", self.reg.values("HKCU", APPROVED) if ("HKCU", APPROVED.lower()) in self.reg.tree else {})

    def test_disable_then_undo_restores_previous_state(self):
        plan = plan_startup_change(self.repo, self.key("Discord"), False, self.reg, False)
        aid = apply_plan(self.repo, self.reg, self.reg, plan)
        self.assertEqual(self.reg.values("HKCU", APPROVED)["Discord"][0], 3)
        self.assertEqual(list_actions(self.repo)[0]["status"], "applied")
        undo_action(self.repo, self.reg, self.reg, aid)
        self.assertNotIn("Discord", self.reg.values("HKCU", APPROVED))  # value did not exist before => removed again
        self.assertEqual(list_actions(self.repo)[0]["status"], "undone")
        with self.assertRaises(ActionError):
            undo_action(self.repo, self.reg, self.reg, aid)

    def test_undo_restores_a_previously_stored_value(self):
        self.reg.set("HKCU", APPROVED, Discord=approved_blob(True))
        plan = plan_startup_change(self.repo, self.key("Discord"), False, self.reg, False)
        aid = apply_plan(self.repo, self.reg, self.reg, plan)
        undo_action(self.repo, self.reg, self.reg, aid)
        self.assertEqual(self.reg.values("HKCU", APPROVED)["Discord"], approved_blob(True))

    def test_machine_wide_entry_needs_admin_and_rewind_never_elevates(self):
        plan = plan_startup_change(self.repo, self.key("Machine"), False, self.reg, is_admin=False)
        self.assertIn("administrator", plan.blocked_reason)
        with self.assertRaises(ActionError):
            apply_plan(self.repo, self.reg, self.reg, plan)
        self.assertEqual(plan_startup_change(self.repo, self.key("Machine"), False, self.reg, is_admin=True).blocked_reason, None)

    def test_already_in_requested_state_is_blocked(self):
        self.assertIn("already", plan_startup_change(self.repo, self.key("Discord"), True, self.reg, False).blocked_reason)

    def test_runonce_and_unknown_locations_are_not_toggleable(self):
        self.assertIsNone(target_for("HKCU RunOnce", "x", None))
        self.assertEqual(target_for("User Startup folder", "tool", "tool.lnk")[2], "tool.lnk")

    def test_next_snapshot_reports_the_change_as_a_sentence(self):
        plan = plan_startup_change(self.repo, self.key("Discord"), False, self.reg, False)
        apply_plan(self.repo, self.reg, self.reg, plan)
        eng = SnapshotEngine(self.repo, [StartupCollector(self.reg, folders=[])], clock=clock(T0 + timedelta(minutes=5)), timeout_s=5)
        out = eng.take("full")
        self.assertTrue(any("was disabled" in c.semantic_text for c in out.changes))


class AutostartTests(unittest.TestCase):
    def test_enable_disable_roundtrip(self):
        reg = InMemoryRegistry()
        self.assertFalse(autostart.is_enabled(reg))
        autostart.enable(reg, reg, ["C:\\Py Dir\\pythonw.exe", "-m", "rewind", "monitor"])
        self.assertTrue(autostart.is_enabled(reg))
        self.assertIn('"C:\\Py Dir\\pythonw.exe"', reg.values("HKCU", autostart.RUN)[autostart.NAME])
        autostart.disable(reg)
        self.assertFalse(autostart.is_enabled(reg))


class HistoryTests(unittest.TestCase):
    def test_boot_analysis_flags_a_slower_boot_and_names_startup_changes(self):
        svc = run_scenario("demo-slowdown", os.path.join(tempfile.mkdtemp(), "s.db"))
        a = analyse_boots(svc.repo, 90, default_base() + timedelta(days=1))
        self.assertTrue(a.slower)
        self.assertEqual(round(a.baseline_seconds), 25)
        self.assertIn("startup entry was added", a.message)
        self.assertIn("cannot establish", a.message)

    def test_boot_analysis_with_no_data_is_honest(self):
        self.assertIn("No boot durations", analyse_boots(make_repo()).message)

    def test_storage_report_sentence_and_downsample(self):
        repo = make_repo()
        repo.insert_metrics(T0, [Metric("disk_used_gb:C:", 180.0, T0 - timedelta(days=6))])
        repo.insert_metrics(T0, [Metric("disk_used_gb:C:", 221.0, T0)])
        r = storage_report(repo, "C:", "7d", now=T0 + timedelta(minutes=1))
        self.assertEqual(round(r.delta_gb), 41)
        self.assertIn("increased by 41 GB since last week", r.sentence)
        pts = [(T0 + timedelta(minutes=i), float(i)) for i in range(1000)]
        self.assertLessEqual(len(downsample(pts, 100)), 100)

    def test_health_series_contains_the_demo_cpu_rise(self):
        svc = run_scenario("demo-slowdown", os.path.join(tempfile.mkdtemp(), "s.db"))
        cpu = next(s for s in health_series(svc.repo, "7d", default_base() + timedelta(days=1)) if s.name == "cpu_usage_pct")
        self.assertGreater(cpu.last, cpu.first + 3)


class ProcessAndDoctorTests(unittest.TestCase):
    def test_top_processes_aggregates_and_ignores_idle(self):
        rows = [("chrome.exe", 3.0, 300), ("chrome.exe", 4.0, 200), ("System Idle Process", 90, 0), ("a.exe", 1, 10)]
        top = top_processes(rows, 2)
        self.assertEqual(top[0], ("chrome.exe", 7.0, 500))
        self.assertEqual(len(top), 2)

    def test_related_process_adds_correlation_points_in_demo(self):
        svc = run_scenario("demo-slowdown", os.path.join(tempfile.mkdtemp(), "s.db"))
        res = svc.investigate("slow_pc", demo_problem_time(default_base()), save=False)
        top = res.findings[0]
        self.assertTrue(any(r.label == "Related process" and "xyzupdater" in r.explanation for r in top.reasons))

    def test_doctor_reports_collector_status_and_failures(self):
        ok, bad = MockCollector("applications"), MockCollector("services", ("service",))
        bad.fail_with = PermissionError("denied")
        checks = run_doctor([ok, bad])
        by = {c.name: c for c in checks}
        self.assertEqual(by["Collector applications"].status, "ok")
        self.assertEqual(by["Collector services"].status, "fail")
        self.assertIn("ACCESS_DENIED", by["Collector services"].detail)
        self.assertIn("Problems found", format_doctor(checks))


if __name__ == "__main__":
    unittest.main()


class HubAndReviewTests(unittest.TestCase):
    def setUp(self):
        self.svc = run_scenario("demo-slowdown", os.path.join(tempfile.mkdtemp(), "s.db"))

    def test_hub_stats_cover_every_card_with_real_numbers(self):
        stats = self.svc.hub_stats()
        for key in ("whatchanged", "timeline", "investigate", "health", "boot", "software", "services", "startup",
                    "drivers", "netconfig", "snapshots", "reports"):
            self.assertIn(key, stats)
        self.assertEqual(stats["software"][0], "151")  # 150 baseline + the simulated install
        self.assertEqual(stats["startup"][0], "7")
        self.assertEqual(stats["boot"][0], "41 s")

    def test_review_state_and_badge(self):
        before = self.svc.unreviewed_count()
        self.assertGreater(before, 0)
        self.svc.mark_reviewed()
        self.assertEqual(self.svc.unreviewed_count(), 0)

    def test_delete_investigation_removes_its_findings(self):
        res = self.svc.investigate("slow_pc", demo_problem_time(default_base()))
        self.assertIsNotNone(self.svc.repo.get_investigation(res.id))
        self.svc.delete_investigation(res.id)
        self.assertIsNone(self.svc.repo.get_investigation(res.id))
        self.assertEqual(self.svc.repo.scalar("SELECT COUNT(*) FROM investigation_findings WHERE investigation_id=?", (res.id,)), 0)


class SettingsAreLiveTests(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self._old = os.environ.get("REWIND_HOME")
        os.environ["REWIND_HOME"] = self.home

    def tearDown(self):
        if self._old is None:
            os.environ.pop("REWIND_HOME", None)
        else:
            os.environ["REWIND_HOME"] = self._old

    def test_running_monitor_reloads_changed_intervals(self):
        from rewind.config.settings import Settings
        from rewind.core import paths
        from rewind.monitor.worker import MonitorWorker
        from rewind.services.facade import RewindService
        svc = RewindService(os.path.join(self.home, "m.db"), Settings(), collectors=[MockCollector()])
        w = MonitorWorker(svc)
        self.assertFalse(w.reload_settings())
        Settings(light_interval_minutes=3, full_interval_minutes=20, event_triggers=False).save(paths.config_path())
        self.assertTrue(w.reload_settings())
        self.assertEqual((w.scheduler.light_s, w.scheduler.full_s), (180, 1200))
        self.assertFalse(svc.settings.event_triggers)
        w.notify_change()
        self.assertFalse(w._trigger.is_set())  # event snapshots ignored while the setting is off

    def test_toggling_event_log_and_performance_logs_changes_the_collector_set(self):
        from rewind.config.settings import Settings
        from rewind.services.facade import RewindService
        cols = [MockCollector("event_log", ()), MockCollector("system_metrics", ()), MockCollector("processes", ()), MockCollector("applications")]
        svc = RewindService(os.path.join(self.home, "c.db"), Settings(), collectors=cols)
        self.assertEqual(len(svc.collectors), 4)
        svc.settings.event_log_enabled = False
        self.assertEqual({c.name for c in svc.collectors}, {"system_metrics", "processes", "applications"})
        svc.settings.performance_logs = False
        self.assertEqual({c.name for c in svc.collectors}, {"applications"})

    def test_new_settings_validate_and_round_trip(self):
        from rewind.config.settings import Settings
        s = Settings(theme_mode="light", accent="Violet", ui_scale=115, animations=False)
        s.save()
        loaded = Settings.load()
        self.assertEqual((loaded.theme_mode, loaded.accent, loaded.ui_scale, loaded.animations), ("light", "Violet", 115, False))
        bad = Settings(theme_mode="neon", accent="Pink", ui_scale=77, notify_min_severity="low").validate()
        self.assertEqual((bad.theme_mode, bad.accent, bad.ui_scale, bad.notify_min_severity), ("dark", "Emerald", 0, "HIGH"))
