import os
import tempfile
import unittest
from datetime import timedelta

from rewind.core.clock import utcnow
from rewind.reports.builder import build_report
from rewind.reports.exporters import to_csv, to_html, to_json
from rewind.simulation.scenarios import SCENARIOS, default_base, demo_problem_time, run_scenario


def sim(name):
    return run_scenario(name, os.path.join(tempfile.mkdtemp(), "sim.db"))


class ScenarioTests(unittest.TestCase):
    def test_every_scenario_runs_and_produces_changes_except_baseline(self):
        for name in SCENARIOS:
            with self.subTest(name):
                svc = sim(name)
                self.assertTrue(svc.is_simulation)
                base = default_base()
                changes = svc.repo.changes_between(base, base + timedelta(days=2))
                self.assertGreater(len(changes), 0, name)
                self.assertEqual(svc.repo.changes_between(base - timedelta(days=5), base), [])  # baseline: no changes
                svc.close()

    def test_demo_timeline_matches_the_specified_story(self):
        svc = sim("demo-slowdown")
        base = default_base()
        texts = [c.semantic_text for c in svc.repo.changes_between(base, base + timedelta(days=1))]
        order = ["Application installed: XYZ Cleaner", "Service created: XYZ Updater", "Startup entry added: XYZ Cleaner",
                 "Scheduled task added", "DNS servers on Ethernet changed"]
        for needle in order:
            self.assertTrue(any(needle in t for t in texts), needle)
        entries = svc.timeline(base - timedelta(days=1))
        self.assertTrue(any(e.kind == "group" and "XYZ Cleaner" in e.title for e in entries))
        self.assertEqual(sum(1 for e in entries if e.category == "event"), 2)  # two boots

    def test_investigation_ranks_the_installation_and_explains_without_claiming_causation(self):
        svc = sim("demo-slowdown")
        res = svc.investigate("slow_pc", demo_problem_time(default_base()))
        top = res.findings[0]
        self.assertGreaterEqual(top.score, 60)
        self.assertIn("XYZ", top.change.semantic_text)
        dns = next(f for f in res.findings if "DNS" in f.change.semantic_text)
        self.assertLess(dns.score, top.score)
        self.assertTrue(any("CPU" in o for o in res.observations))
        self.assertTrue(any("Boot duration" in o for o in res.observations))
        self.assertIn("does not prove causation", res.headline)
        self.assertIn("not the probability", res.disclaimer)
        self.assertIsNotNone(res.id)

    def test_before_after_counts(self):
        svc = sim("demo-slowdown")
        res = svc.investigate("slow_pc", demo_problem_time(default_base()), save=False)
        ba = res.before_after
        self.assertEqual(ba.counts_after["application"] - ba.counts_before["application"], 1)
        self.assertEqual(ba.counts_after["startup"] - ba.counts_before["startup"], 1)
        self.assertEqual(ba.counts_after["service"] - ba.counts_before["service"], 1)

    def test_reports_in_all_text_formats(self):
        svc = sim("demo-slowdown")
        res = svc.investigate("slow_pc", demo_problem_time(default_base()))
        report = build_report(res)
        html = to_html(report)
        self.assertIn("not the probability", html)
        self.assertIn("XYZ", html)
        self.assertIn("XYZ Cleaner", html)
        self.assertEqual(json_load(to_json(report))["investigation"]["problem_kind"], "slow_pc")
        self.assertIn("correlation_score", to_csv(report).splitlines()[0])
        d = tempfile.mkdtemp()
        for fmt in ("html", "json", "csv"):
            p = svc.export_report(res, fmt, os.path.join(d, f"r.{fmt}"))
            self.assertTrue(p.exists() and p.stat().st_size > 50)
        self.assertEqual(len(svc.reports()), 3)

    def test_html_report_escapes_hostile_names(self):
        svc = sim("demo-slowdown")
        res = svc.investigate("slow_pc", demo_problem_time(default_base()), save=False)
        res.findings[0].change.semantic_text = "<script>alert(1)</script>"
        self.assertNotIn("<script>alert(1)</script>", to_html(build_report(res)))

    def test_snapshot_compare_and_explorer(self):
        svc = sim("demo-slowdown")
        snaps = sorted(svc.snapshots(), key=lambda s: s["id"])
        cmp = svc.compare_snapshots(snaps[0]["id"], snaps[3]["id"])
        added = [c.semantic_text for c in cmp.result.changes if c.change_type == "added"]
        self.assertTrue(any("XYZ Cleaner" in a for a in added))
        state = svc.snapshot_state(snaps[0]["id"])
        self.assertEqual(len(state["application"]), 150)
        self.assertEqual(len(state["startup"]), 6)

    def test_what_changed_summary(self):
        svc = sim("software-update")
        wc = svc.what_changed(utcnow() - timedelta(days=3))
        self.assertTrue(any("applications updated" in l for l in wc.low_summaries))

    def test_status_uses_simulation_flag(self):
        self.assertTrue(sim("dns-change").status()["simulation"])


def json_load(s):
    import json
    return json.loads(s)


if __name__ == "__main__":
    unittest.main()
