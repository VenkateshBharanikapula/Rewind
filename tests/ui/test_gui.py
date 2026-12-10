"""Real Qt tests (offscreen). They run wherever PySide6 is installed - e.g. your Windows venv - and skip elsewhere.

    python -m unittest discover -s tests/ui -t .        (or: pytest tests/ui)
"""
import os
import tempfile
import threading
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("REWIND_HOME", tempfile.mkdtemp(prefix="rewind-ui-test-"))

try:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
    HAVE_QT = True
except ImportError:  # pragma: no cover
    HAVE_QT = False


def pump(app, seconds: float = 4.0) -> None:
    """Run the event loop until every background task has delivered (or the timeout elapses)."""
    from rewind.ui import aio
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        if not aio._LIVE:
            break
        time.sleep(0.005)
    for _ in range(5):
        app.processEvents()


@unittest.skipUnless(HAVE_QT, "PySide6 is not installed")
class GuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from rewind.simulation.scenarios import run_scenario
        from rewind.ui.aio import Aio
        from rewind.ui.tooltips import TooltipEngine
        cls.app = QApplication.instance() or QApplication([])
        cls.svc = run_scenario("demo-slowdown", os.path.join(tempfile.mkdtemp(), "ui.db"))
        Aio.init(cls.svc)
        cls.tips = TooltipEngine()

    def make_window(self, mode="dark", accent="Emerald"):
        from rewind.ui import tokens as tk
        from rewind.ui.app import MainWindow, native_palette
        tk.set_scale(100, 1080)
        tk.set_theme(mode, accent, True)
        self.app.setPalette(native_palette())
        self.app.setStyleSheet(tk.stylesheet())
        self.svc.settings.theme_mode, self.svc.settings.accent = mode, accent
        win = MainWindow(self.svc, self.app, self.tips)
        win.resize(1400, 860)
        win.show()
        pump(self.app)
        self.addCleanup(win.sampler.stop)
        self.addCleanup(win.close)
        return win

    # -------------------------------------------------------------- components
    def test_button_size_hint_has_no_recursion_and_is_sane(self):
        from rewind.ui.controls import ArrowButton, Btn, PrimaryButton
        buttons = [Btn(t, v, s, icon=i, trailing=tr) for t in ("", "OK", "A much longer button caption") for v in ("primary", "secondary", "ghost", "tab")
                   for s in (13, 16) for i in (None, "check") for tr in (False, True)]
        buttons += [PrimaryButton("Go"), ArrowButton("Open")]
        for b in buttons:
            hint = b.sizeHint()                         # would raise RecursionError with the old implementation
            self.assertGreater(hint.width(), 0)
            self.assertGreater(hint.height(), 0)
            self.assertEqual(b.minimumSizeHint(), hint)
        long_, short = Btn("A much longer button caption", "secondary"), Btn("OK", "secondary")
        self.assertGreater(long_.sizeHint().width(), short.sizeHint().width())

    def test_buttons_busy_and_hover_states_do_not_crash(self):
        from rewind.ui.controls import Btn
        b = Btn("Run", "primary", icon="pulse")
        b.show()
        b.set_busy(True)
        self.assertFalse(b.isEnabled())
        pump(self.app, 0.1)
        b.set_busy(False)
        self.assertTrue(b.isEnabled())
        b.grab()

    def test_view_state_transitions(self):
        from PySide6.QtWidgets import QWidget
        from rewind.ui.states import ViewState
        v = ViewState(QWidget())
        v.show_empty("Nothing", "Nothing here")
        self.assertEqual(v.currentIndex(), ViewState.EMPTY)
        v.show_error("boom", lambda: None)
        self.assertEqual(v.currentIndex(), ViewState.ERROR)
        v.show_loading()
        time.sleep(0.2)
        pump(self.app, 0.3)
        self.assertEqual(v.currentIndex(), ViewState.LOADING)
        v.show_content()
        self.assertEqual(v.currentIndex(), ViewState.CONTENT)
        v.show_loading()                       # content is kept visible while refreshing
        self.assertEqual(v.currentIndex(), ViewState.CONTENT)

    def test_virtualised_change_list_handles_thousands_of_rows(self):
        from datetime import datetime, timezone
        from rewind.core.constants import Severity
        from rewind.timeline.engine import TimelineEntry
        from rewind.ui.lists import ChangeList
        lst = ChangeList()
        lst.resize(800, 600)
        rows = [("entry", TimelineEntry(datetime(2026, 1, 1, tzinfo=timezone.utc), "change", f"Change {i}", "detail", Severity.LOW, "application"), False)
                for i in range(20000)]
        t0 = time.perf_counter()
        lst.set_rows(rows)
        lst.show()
        lst.grab()
        self.assertLess(time.perf_counter() - t0, 2.0, "20 000 rows must cost about the same as 20 (virtualised)")
        self.assertEqual(lst.count(), 20000)

    def test_toast_shows_and_clears(self):
        from rewind.ui.controls import Toast, toast
        win = self.make_window()
        toast("Saved", "ok", 100)
        self.assertIsNotNone(Toast._current)
        pump(self.app, 0.6)

    # --------------------------------------------------------- background work
    def test_background_task_runs_off_the_gui_thread_and_delivers_on_it(self):
        from rewind.ui.aio import run_query
        seen = {}
        main = threading.current_thread()

        def fetch(svc):
            seen["worker"] = threading.current_thread()
            seen["svc_is_clone"] = svc is not self.svc and svc.conn is not self.svc.conn
            return len(svc.snapshots(10))

        run_query(fetch, lambda r: seen.update(result=r, cb=threading.current_thread()), None, "t")
        pump(self.app)
        self.assertIsNot(seen["worker"], main)
        self.assertTrue(seen["svc_is_clone"])
        self.assertIs(seen["cb"], main)
        self.assertGreater(seen["result"], 0)

    def test_errors_are_delivered_to_the_error_callback(self):
        from rewind.ui.aio import run_query
        got = []
        run_query(lambda svc: 1 / 0, lambda r: got.append(("ok", r)), lambda e: got.append(("err", type(e).__name__)), "t")
        pump(self.app)
        self.assertEqual(got, [("err", "ZeroDivisionError")])

    def test_stale_results_are_dropped_when_a_newer_load_starts(self):
        from rewind.ui.screens import Screen
        scr = Screen()
        out = []

        def slow(svc):
            time.sleep(0.3)
            return "old"

        scr.load(slow, out.append, None, "a")
        scr.load(lambda svc: "new", out.append, None, "b")
        pump(self.app, 2.0)
        time.sleep(0.35)
        pump(self.app, 1.0)
        self.assertEqual(out, ["new"])

    def test_failed_load_shows_the_error_state_with_retry(self):
        from PySide6.QtWidgets import QWidget
        from rewind.ui.screens import Screen
        from rewind.ui.states import ViewState
        scr, state = Screen(), ViewState(QWidget())
        scr.load(lambda svc: 1 / 0, lambda r: None, state, "x")
        pump(self.app)
        self.assertEqual(state.currentIndex(), ViewState.ERROR)

    # ------------------------------------------------------ app / navigation
    def test_every_screen_opens_in_dark_and_light_without_errors(self):
        from rewind.ui.navmap import NAV_TITLES
        for mode in ("dark", "light"):
            win = self.make_window(mode)
            for key in NAV_TITLES:
                with self.subTest(mode=mode, screen=key):
                    win.go(key)
                    pump(self.app)
                    self.assertEqual(win.current_key, key)
                    self.assertEqual(win.header.title.text(), NAV_TITLES[key])
                    win.screen(key).grab()          # force a full paint of the screen

    def test_navigation_syncs_sidebar_selection(self):
        win = self.make_window()
        win.go("timeline")
        pump(self.app)
        self.assertTrue(win.sidebar.items["timeline"].active)
        self.assertFalse(win.sidebar.items["home"].active)
        win.go("software")                        # child of History: its group must expand
        self.assertTrue(win.sidebar.items["history"].expanded)

    def test_screens_are_created_lazily(self):
        win = self.make_window()
        built = len(win.screens)
        self.assertLess(built, len(win.factories) // 2, "only the opening screen(s) should exist at startup")
        win.go("drivers")
        pump(self.app)
        self.assertEqual(len(win.screens), built + 1)

    def test_theme_switch_rebuilds_everything_and_keeps_the_page(self):
        from rewind.ui import tokens as tk
        win = self.make_window("dark")
        win.go("timeline")
        pump(self.app)
        win._set_theme_mode("light")
        pump(self.app)
        self.assertEqual(tk.T.name, "Daylight")
        self.assertEqual(win.current_key, "timeline")
        win.go("home")
        pump(self.app)
        win.screen("home").grab()
        win._set_theme_mode("dark")
        pump(self.app)
        self.assertEqual(tk.T.name, "Neo's Noir")

    def test_accent_change_applies_and_persists(self):
        from rewind.ui import tokens as tk
        win = self.make_window()
        win._set_accent("Violet")
        pump(self.app)
        self.assertEqual(tk.T.accent_name, "Violet")
        self.assertEqual(self.svc.settings.accent, "Violet")

    def test_layout_follows_window_size_and_maximize_state(self):
        from rewind.ui.tokens import u
        win = self.make_window()
        for w, h in ((1100, 720), (1920, 1080), (2560, 1440)):
            win.resize(w, h)
            pump(self.app, 0.3)
            self.assertGreaterEqual(win.width(), win.minimumWidth())
            self.assertGreater(win.pages.width(), 400)
            self.assertLessEqual(win.sidebar.width() + win.pages.width(), win.width())
            win.grab()
        win.setWindowState(Qt.WindowMaximized)
        pump(self.app, 0.3)
        if win.isMaximized():
            self.assertEqual(win._pad.contentsMargins().left(), u(14))
        win.setWindowState(Qt.WindowNoState)
        pump(self.app, 0.3)
        self.assertEqual(win._pad.contentsMargins().left(), u(18))

    def test_navigation_latency_budget(self):
        """Generous budgets (CI machines vary); real numbers come from scripts/gui_bench.py."""
        from rewind.ui.navmap import NAV_TITLES
        win = self.make_window()
        slow = []
        for key in NAV_TITLES:
            t0 = time.perf_counter()
            win.go(key)
            cold = time.perf_counter() - t0
            pump(self.app)
            t1 = time.perf_counter()
            win.go(key)
            warm = time.perf_counter() - t1
            if cold > 2.0 or warm > 0.5:
                slow.append((key, round(cold, 3), round(warm, 3)))
        self.assertEqual(slow, [], "navigation call blocked the GUI thread too long")

    def test_gauges_do_not_restart_animations_for_unchanged_values(self):
        from rewind.ui.kit import Gauge
        g = Gauge()
        g.set(0.5, "50")
        pump(self.app, 0.9)
        g._anim.stop()
        g.set(0.5, "50")
        self.assertNotEqual(g._anim.state(), g._anim.State.Running)

    def test_settings_screen_controls_are_wired(self):
        win = self.make_window()
        win.go("settings")
        pump(self.app)
        scr = win.screen("settings")
        self.assertEqual(scr.stack.count(), 6)
        for i in range(6):
            scr.tabs.set_current(str(i))
            scr.stack.setCurrentIndex(i)
            scr.grab()

    def test_search_popup_rows_and_keyboard_selection(self):
        from types import SimpleNamespace
        from rewind.ui.controls import SuggestPopup
        p = SuggestPopup()
        p.set_rows("Top results", [("Alpha", "application", ("hit", SimpleNamespace(title="Alpha"))), ("All", "all results", ("all", "a"))])
        self.assertEqual(len(p.rows), 2)
        p.step(1)
        self.assertEqual(p.current()[0], "hit")
        p.step(1)
        self.assertEqual(p.current()[0], "all")
        p.step(1)
        self.assertEqual(p.current()[0], "hit")


if __name__ == "__main__":
    unittest.main()
