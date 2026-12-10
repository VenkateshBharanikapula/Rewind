"""Static guards for the performance/responsiveness rules (Qt-free, run everywhere).

Each rule corresponds to a measured or reasoned cause of UI lag; see docs/perf/analysis.md.
"""
import ast
import pathlib
import sqlite3
import tempfile
import os
import threading
import unittest
from datetime import timedelta

UI = pathlib.Path(__file__).resolve().parents[2] / "src/rewind/ui"
HEAVY = {"take_snapshot", "run_retention", "vacuum", "export_report", "doctor", "compare_snapshots", "snapshot_state", "investigate",
         "apply_startup", "undo_action", "run_investigation"}


def trees():
    for f in sorted(UI.glob("*.py")):
        yield f.name, ast.parse(f.read_text(encoding="utf-8"))


def parents(tree):
    for node in ast.walk(tree):
        for ch in ast.iter_child_nodes(node):
            ch._parent = node
    return tree


class RecursionAndStylingRules(unittest.TestCase):
    def test_btn_sizehint_never_calls_minimumsizehint(self):
        """QPushButton::minimumSizeHint() calls sizeHint(); calling it back recursed on every layout pass (RecursionError)."""
        src = (UI / "controls.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        btn = next(n for n in ast.walk(tree) if isinstance(n, ast.ClassDef) and n.name == "Btn")
        size_hint = next(n for n in btn.body if isinstance(n, ast.FunctionDef) and n.name == "sizeHint")
        calls = [c.func.attr for c in ast.walk(size_hint) if isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute)]
        self.assertNotIn("minimumSizeHint", calls)
        self.assertNotIn("super", [c.func.id for c in ast.walk(size_hint) if isinstance(c, ast.Call) and isinstance(c.func, ast.Name)])
        mins = next(n for n in btn.body if isinstance(n, ast.FunctionDef) and n.name == "minimumSizeHint")
        self.assertNotIn("minimumSizeHint", [c.func.attr for c in ast.walk(mins) if isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute)])

    def test_text_labels_do_not_create_per_widget_stylesheets(self):
        kit = ast.parse((UI / "kit.py").read_text(encoding="utf-8"))
        text = next(n for n in ast.walk(kit) if isinstance(n, ast.ClassDef) and n.name == "Text")
        used = [c.func.attr for c in ast.walk(text) if isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute)]
        self.assertNotIn("setStyleSheet", used)

    def test_no_whole_page_opacity_effects_on_navigation(self):
        for name in ("shell.py", "app.py", "screens.py", "history.py"):
            src = (UI / name).read_text(encoding="utf-8")
            self.assertNotIn("fade_in(self.currentWidget()", src, name)
        self.assertNotIn("QGraphicsOpacityEffect(w)", (UI / "shell.py").read_text(encoding="utf-8"))

    def test_decorative_art_is_cached_not_repainted(self):
        kit = (UI / "kit.py").read_text(encoding="utf-8")
        self.assertIn("_background", kit)
        self.assertIn("Card._cache", kit)


class GuiThreadRules(unittest.TestCase):
    def test_refresh_methods_never_query_the_service_directly(self):
        bad = []
        for name, tree in trees():
            parents(tree)
            for cls in [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]:
                for fn in [n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name in ("refresh", "update_live")]:
                    for node in ast.walk(fn):
                        if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Attribute) and isinstance(node.value.value, ast.Name)
                                and node.value.value.id == "self" and node.value.attr == "svc"):
                            inner, p = False, node
                            while p is not fn and hasattr(p, "_parent"):
                                p = p._parent
                                inner |= isinstance(p, (ast.FunctionDef, ast.Lambda)) and p is not fn
                            if not inner:
                                bad.append(f"{name}:{cls.name}.{fn.name}:{node.attr}")
        self.assertEqual(bad, [], "refresh()/update_live() run on the GUI thread; fetch via self.load(...) on a worker")

    def test_heavy_operations_only_run_inside_worker_callbacks(self):
        bad = []
        for name, tree in trees():
            if name in ("background.py", "aio.py"):
                continue
            parents(tree)
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in HEAVY:
                    p, in_worker = node, False
                    while hasattr(p, "_parent"):
                        p = p._parent
                        if isinstance(p, ast.Lambda):
                            in_worker = True
                        if isinstance(p, ast.FunctionDef):
                            # nested function (fetch/job/render closure) vs a method defined directly on a class
                            in_worker = isinstance(getattr(p, "_parent", None), (ast.FunctionDef,)) or in_worker
                            break
                    if not in_worker:
                        bad.append(f"{name}:{node.lineno}:{node.func.attr}")
        self.assertEqual(bad, [], "heavy calls must run through run_query()/run_in_background()")

    def test_screens_are_constructed_lazily(self):
        app = (UI / "app.py").read_text(encoding="utf-8")
        self.assertIn("self.factories", app)
        self.assertNotIn('add("home"', app)


class DatabaseThreadSafetyTests(unittest.TestCase):
    def setUp(self):
        from rewind.config.settings import Settings
        from rewind.services.facade import RewindService
        from rewind.simulation.scenarios import run_scenario
        self.svc = run_scenario("software-install", os.path.join(tempfile.mkdtemp(), "t.db"))
        self.Settings, self.Service = Settings, RewindService

    def test_connections_cannot_be_shared_across_threads(self):
        errors = []

        def use():
            try:
                self.svc.conn.execute("SELECT 1")
            except sqlite3.ProgrammingError as exc:
                errors.append(exc)

        t = threading.Thread(target=use)
        t.start()
        t.join()
        self.assertEqual(len(errors), 1, "a connection used from a second thread must fail loudly")

    def test_clone_gives_a_worker_its_own_connection(self):
        out = {}

        def work():
            w = self.svc.clone()
            out["rows"] = len(w.snapshots(50))
            out["same"] = w.conn is self.svc.conn
            w.close()

        t = threading.Thread(target=work)
        t.start()
        t.join()
        self.assertGreater(out["rows"], 0)
        self.assertFalse(out["same"])


class QueryEfficiencyTests(unittest.TestCase):
    def test_investigation_does_not_issue_one_query_per_process_name(self):
        from rewind.simulation.scenarios import default_base, demo_problem_time, run_scenario
        svc = run_scenario("demo-slowdown", os.path.join(tempfile.mkdtemp(), "t.db"))
        n = []
        svc.conn.set_trace_callback(lambda _s: n.append(1))
        svc.investigate("slow_pc", demo_problem_time(default_base()), save=False)
        self.assertLess(len(n), 120, f"{len(n)} statements: N+1 regression in processes_after")

    def test_metrics_with_prefix_matches_per_series_queries(self):
        from rewind.domain.models import Metric
        from tests.helpers import T0, make_repo
        repo = make_repo()
        repo.insert_metrics(T0, [Metric("proc_cpu_pct:a.exe", 1.0, T0), Metric("proc_cpu_pct:b.exe", 2.0, T0), Metric("other", 9.0, T0)])
        got = repo.metrics_with_prefix("proc_cpu_pct:", T0 - timedelta(hours=1), T0 + timedelta(hours=1))
        self.assertEqual(sorted(got), ["proc_cpu_pct:a.exe", "proc_cpu_pct:b.exe"])
        self.assertEqual(got["proc_cpu_pct:b.exe"][0][1], 2.0)

    def test_optional_collector_problems_do_not_degrade_snapshot_status(self):
        from rewind.snapshots.engine import SnapshotEngine
        from tests.helpers import MockCollector, app, clock, make_repo
        repo = make_repo()
        req, opt = MockCollector("applications"), MockCollector("event_log", (), required=False)
        req.items = [app("A")]
        opt.status = "partial"
        out = SnapshotEngine(repo, [req, opt], clock=clock(), timeout_s=5).take("full")
        self.assertEqual(out.status, "complete")
        req.status = "partial"
        self.assertEqual(SnapshotEngine(repo, [req, opt], clock=clock(), timeout_s=5).take("full").status, "partial")


if __name__ == "__main__":
    unittest.main()
