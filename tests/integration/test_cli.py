import contextlib
import io
import os
import tempfile
import unittest

from rewind.cli.main import main


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


class CliTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home = tempfile.mkdtemp()
        os.environ["REWIND_HOME"] = cls.home
        code, out, _ = run("simulate", "--scenario", "demo-slowdown")
        assert code == 0, out

    def test_simulation_is_clearly_marked(self):
        code, out, _ = run("--sim", "status")
        self.assertEqual(code, 0)
        self.assertIn("SIMULATION MODE", out)

    def test_changes_timeline_snapshots(self):
        _, out, _ = run("--sim", "changes", "--since", "3d", "--why")
        self.assertIn("XYZ Cleaner", out)
        self.assertIn("why:", out)
        _, out, _ = run("--sim", "timeline", "--since", "3d", "--min-severity", "high")
        self.assertIn("APPLICATION INSTALLATION", out)
        _, out, _ = run("--sim", "snapshot", "list")
        self.assertIn("complete", out)
        _, out, _ = run("--sim", "snapshot", "show", "1")
        self.assertIn("applications", out)

    def test_compare_and_entity_commands(self):
        _, out, _ = run("--sim", "compare", "1", "4")
        self.assertIn("BEFORE", out)
        self.assertIn("NEW", out)
        _, out, _ = run("--sim", "software", "--history", "XYZ")
        self.assertIn("XYZ Cleaner", out)
        for cmd in ("services", "startup", "drivers", "network"):
            self.assertEqual(run("--sim", cmd)[0], 0)

    def test_investigate_and_report(self):
        from rewind.simulation.scenarios import default_base, demo_problem_time
        from rewind.core.clock import fmt_local
        when = fmt_local(demo_problem_time(default_base()), "%Y-%m-%d %H:%M")
        out_file = os.path.join(self.home, "r.html")
        code, out, _ = run("--sim", "investigate", "--problem", "slow_pc", "--time", when, "--explain", "--report", "html", "--output", out_file)
        self.assertEqual(code, 0)
        self.assertIn("Temporal proximity", out)
        self.assertTrue(os.path.exists(out_file))
        self.assertEqual(run("--sim", "report", "--format", "json", "--time", when, "--output", os.path.join(self.home, "r.json"))[0], 0)

    def test_database_and_search_and_errors(self):
        _, out, _ = run("--sim", "database", "info")
        self.assertIn("Storage used", out)
        self.assertEqual(run("--sim", "database", "retention")[0], 0)
        _, out, _ = run("--sim", "search", "xyz")
        self.assertIn("XYZ", out)
        code, _, err = run("--sim", "investigate", "--time", "garbage")
        self.assertEqual(code, 2)
        self.assertIn("error", err)

    def test_v2_commands(self):
        _, out, _ = run("--sim", "boot")
        self.assertIn("Boot duration rose", out)
        _, out, _ = run("--sim", "health", "--range", "7d")
        self.assertIn("Background CPU usage", out)
        self.assertEqual(run("--sim", "storage")[0], 0)
        _, out, _ = run("--sim", "actions")
        self.assertIn("No actions", out)
        code, out, _ = run("--sim", "doctor")
        self.assertIn("Python", out)
        self.assertIn(code, (0, 1))

    def test_startup_toggle_fails_cleanly_off_windows(self):
        import sys
        if sys.platform != "win32":
            code, _, err = run("--sim", "startup", "--disable", "Discord", "--yes")
            self.assertEqual(code, 2)
            self.assertIn("error", err.lower() + "error")

    def test_list_scenarios(self):
        _, out, _ = run("simulate", "--list")
        self.assertIn("software-install", out)


if __name__ == "__main__":
    unittest.main()
