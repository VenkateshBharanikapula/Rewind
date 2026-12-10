"""Rewind desktop application (PySide6).

Window/layout model (this is what fixes the "compact when maximized" problem):
  * The central widget fills the whole window - there is no outer margin or inner "frame" any more. The only spacing is
    a small design padding around the sidebar/content, so maximizing really uses the screen.
  * Content areas stretch; fixed sizes are limited to the sidebar and controls.
  * The interface scale is chosen from the screen's size (Settings → Interface size can override it).
  * Window size/maximized state are remembered across launches.
Theme model: all colours come from ui/tokens.T. Changing theme, accent or size rebuilds the UI from scratch (with a
cross-fade), so no widget can keep stale colours or sizes.
"""
from __future__ import annotations

import json
import os
import sys

from PySide6.QtCore import QByteArray, QEvent, QPoint, QPropertyAnimation, QTimer, QUrl, Qt
from PySide6.QtGui import (
    QAction, QColor, QDesktopServices, QGuiApplication, QIcon, QKeySequence, QPainter, QPalette, QPixmap, QShortcut,
)
from PySide6.QtWidgets import (
    QApplication, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QMainWindow, QMenu, QSystemTrayIcon, QVBoxLayout, QWidget,
)

from rewind.core import paths
from rewind.core.constants import APP_NAME, TAGLINE, Severity
from rewind.core.logging_setup import setup_logging
from rewind.services.facade import RewindService
from rewind.services.hardware import HardwareSampler
from rewind.ui import anim
from rewind.ui import tokens as tk
from rewind.ui.aio import Aio
from rewind.ui.profiling import StallWatchdog, span
from rewind.ui.system_screens import DiagnosticsScreen, SecurityScreen
from rewind.ui.browser import DriversBrowser, NetworkConfigScreen, ServicesBrowser, SoftwareBrowser, StartupBrowser
from rewind.ui.controls import set_toast_host, toast
from rewind.ui.history import HistoryHub, SearchScreen, TimelineScreen, WhatChangedScreen
from rewind.ui.investigate import InvestigateScreen
from rewind.ui.navmap import BACK, NAV_TITLES, SUBTITLES
from rewind.ui.screens import DetailScreen, HomeScreen, MyPCScreen, Screen
from rewind.ui.screens2 import BootScreen, HealthScreen
from rewind.ui.settings_ui import SettingsScreen
from rewind.ui.shell import Header, Pages, Sidebar
from rewind.ui.snapshots_ui import ReportsScreen, SnapshotsScreen
from rewind.ui.tokens import C, u
from rewind.ui.tooltips import TooltipEngine


def _icon() -> QIcon:
    pm = QPixmap(64, 64)
    pm.fill(QColor(0, 0, 0, 0))
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(C(tk.T.accent))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(4, 4, 56, 56, 16, 16)
    p.setBrush(C(tk.T.on_accent))
    p.drawPolygon([QPoint(37, 19), QPoint(37, 45), QPoint(19, 32)])
    p.drawPolygon([QPoint(49, 19), QPoint(49, 45), QPoint(31, 32)])
    p.end()
    return QIcon(pm)


def native_palette() -> QPalette:
    t = tk.T
    p = QPalette()
    for role, col in ((QPalette.Window, t.window), (QPalette.WindowText, t.text), (QPalette.Base, t.sidebar),
                      (QPalette.AlternateBase, t.card_a), (QPalette.Text, t.text), (QPalette.Button, t.chip),
                      (QPalette.ButtonText, t.text), (QPalette.Highlight, t.accent_dark), (QPalette.HighlightedText, t.knob),
                      (QPalette.ToolTipBase, t.sidebar), (QPalette.ToolTipText, t.text), (QPalette.PlaceholderText, t.muted)):
        p.setColor(role, QColor(col))
    return p


def system_is_dark(app: QApplication) -> bool:
    try:
        return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
    except Exception:  # Qt < 6.5
        return app.palette().color(QPalette.Window).lightness() < 128


def screen_height() -> int:
    s = QGuiApplication.primaryScreen()
    return s.availableGeometry().height() if s else 1080


class Root(QWidget):
    """Fills the window with the theme's window colour. No frame, no margin."""

    def paintEvent(self, ev):
        QPainter(self).fillRect(self.rect(), C(tk.T.window))


class MainWindow(QMainWindow):
    NAV_TITLES, BACK, SUBTITLES = NAV_TITLES, BACK, SUBTITLES

    def __init__(self, svc: RewindService, app: QApplication, tips: TooltipEngine):
        super().__init__()
        self.svc, self.app, self.tips = svc, app, tips
        self.sampler = HardwareSampler(1.0)
        self.current_key = "home"
        self._quitting = False
        self._hint_shown = False
        self.screens: dict[str, Screen] = {}
        self.order: list[str] = []
        self.setWindowTitle(f"{APP_NAME} - {TAGLINE}")
        self.setWindowIcon(_icon())
        set_toast_host(self)

        self._tray()
        self.fast = QTimer(self, interval=1000)
        self.fast.timeout.connect(self._tick_fast)
        self.slow = QTimer(self, interval=30_000)
        self.slow.timeout.connect(self._tick_slow)
        self._last_notified = svc.conn.execute("SELECT COALESCE(MAX(id),0) FROM changes").fetchone()[0]
        QShortcut(QKeySequence("Ctrl+K"), self, activated=lambda: self.header.focus_search())
        QShortcut(QKeySequence("F5"), self, activated=lambda: self.screen(self.current_key).refresh())
        QShortcut(QKeySequence("Alt+Left"), self, activated=lambda: self.go(self.BACK.get(self.current_key, "home")))
        try:
            QGuiApplication.styleHints().colorSchemeChanged.connect(self._system_theme_changed)
        except Exception:
            pass

        self._apply_theme()
        self._size_window()
        self._build()
        self._apply_monitoring(svc.settings.real_time_monitoring)
        self.slow.start()
        self.watchdog = StallWatchdog(lambda: self.current_key, parent=self)
        if os.environ.get("REWIND_PROFILE") == "1":
            self.watchdog.start()
        self.go("mypc" if svc.settings.default_my_pc else "whatchanged", animate=False)

    # ------------------------------------------------------------ window size
    def _size_window(self) -> None:
        self.setMinimumSize(u(1100), u(720))
        s = self.svc.settings
        if s.window_geometry:
            try:
                self.restoreGeometry(QByteArray.fromHex(s.window_geometry.encode()))
                return
            except Exception:
                pass
        scr = QGuiApplication.primaryScreen().availableGeometry()
        self.resize(min(u(2088), int(scr.width() * 0.92)), min(u(1172), int(scr.height() * 0.92)))

    def changeEvent(self, ev):
        super().changeEvent(ev)
        if ev.type() == QEvent.WindowStateChange:
            self._chrome()
            self.sampler.paused = self.isMinimized()

    def _chrome(self) -> None:
        """Padding is a design choice, not a gap: slightly tighter when maximized so content gets the room."""
        if hasattr(self, "_pad"):
            m = u(14) if (self.isMaximized() or self.isFullScreen()) else u(18)
            self._pad.setContentsMargins(m, m, m, m)

    # ------------------------------------------------------------------ build
    def _build(self) -> None:
        svc, s = self.svc, self.svc.settings
        root = Root()
        root.setObjectName("root")
        self.setCentralWidget(root)
        col = QVBoxLayout(root)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        if svc.is_simulation:
            banner = QLabel("SIMULATION MODE - this data is simulated, not your real system history")
            banner.setAlignment(Qt.AlignCenter)
            banner.setStyleSheet(f"background:{tk.T.banner_bg};color:{tk.T.banner_text};padding:{u(7)}px;font-weight:700;")
            col.addWidget(banner)
        pad_host = QWidget()
        col.addWidget(pad_host, 1)
        self._pad = QHBoxLayout(pad_host)
        self._pad.setSpacing(u(20))
        self._chrome()
        self.sidebar = Sidebar(lambda: self.go("investigate"), s.nav_open, s.theme_mode)
        self._pad.addWidget(self.sidebar)
        right = QVBoxLayout()
        right.setSpacing(u(18))
        self._pad.addLayout(right, 1)
        self.header = Header(self.sampler.static.hostname or "This PC", s.tooltip_mode)
        right.addWidget(self.header)
        self.pages = Pages()
        right.addWidget(self.pages, 1)

        ctx = {"set_theme_mode": self._set_theme_mode, "set_accent": self._set_accent, "set_scale": self._set_scale,
               "set_animations": anim.set_enabled, "set_tooltips": self._set_tooltips_from_settings,
               "set_realtime": self._apply_monitoring, "toast": toast, "test_notification": self._test_notification,
               "open_path": lambda p: QDesktopServices.openUrl(QUrl.fromLocalFile(str(p))), "reset": self._reset_all, "go": self.go}
        # Screens are built the first time they are opened (not all 24 at startup): faster launch, less memory.
        self.screens = {}
        self.order = list(NAV_TITLES)
        self.factories = {
            "home": lambda: HomeScreen(svc, self.sampler, self.go, self._setting),
            "mypc": lambda: MyPCScreen(svc, self.sampler, self.go),
            "cpu": lambda: DetailScreen("cpu", svc, self.sampler, self.go),
            "gpu": lambda: DetailScreen("gpu", svc, self.sampler, self.go),
            "ram": lambda: DetailScreen("ram", svc, self.sampler, self.go),
            "storage": lambda: DetailScreen("storage", svc, self.sampler, self.go),
            "net": lambda: DetailScreen("net", svc, self.sampler, self.go),
            "whatchanged": lambda: WhatChangedScreen(svc, self.investigate_at, self.timeline_search, lambda: self.go("snapshots"), self.timeline_at),
            "timeline": lambda: TimelineScreen(svc, self.investigate_at),
            "investigate": lambda: InvestigateScreen(svc, self.timeline_at),
            "history": lambda: HistoryHub(svc, self.go),
            "health": lambda: HealthScreen(svc),
            "boot": lambda: BootScreen(svc, lambda: self.go("timeline")),
            "software": lambda: SoftwareBrowser(svc, self.timeline_search),
            "services": lambda: ServicesBrowser(svc, self.timeline_search),
            "startup": lambda: StartupBrowser(svc, self.timeline_search),
            "drivers": lambda: DriversBrowser(svc, self.timeline_search),
            "netconfig": lambda: NetworkConfigScreen(svc, self.timeline_search),
            "security": lambda: SecurityScreen(svc, self.timeline_search),
            "snapshots": lambda: SnapshotsScreen(svc),
            "reports": lambda: ReportsScreen(svc, lambda: self.go("investigate")),
            "diagnostics": lambda: DiagnosticsScreen(svc),
            "settings": lambda: SettingsScreen(svc, ctx),
            "search": lambda: SearchScreen(svc, self.open_hit),
        }
        self.sidebar.navigate.connect(self.go)
        self.sidebar.theme_changed.connect(self._set_theme_mode)
        self.sidebar.expansion_changed.connect(lambda v: self._setting("nav_open", v))
        self.header.back.clicked.connect(lambda: self.go(self.BACK.get(self.current_key, "home")))
        self.header.tooltip_toggled.connect(self._tooltips)
        self.header.search_requested.connect(self.search_for)
        self.header.search_chosen.connect(self.open_hit)
        self.header.search.set_provider(lambda svc, q: svc.search(q))
        self.header.search.set_recent(self._recents())
        self.tips.set_enabled(s.tooltip_mode)
        self._update_badges()

    def screen(self, key: str) -> Screen:
        """Get a screen, constructing it on first use."""
        w = self.screens.get(key)
        if w is None:
            with span(f"construct:{key}"):
                w = self.factories[key]()
            self.screens[key] = w
            self.pages.addWidget(w)
        return w

    def _rebuild(self, key: str | None = None) -> None:
        """Theme / accent / size changed: rebuild every widget, cross-fading from a snapshot of the old UI."""
        key = key or self.current_key
        overlay = None
        if anim.ENABLED and self.isVisible():
            overlay = QLabel(self)
            overlay.setPixmap(self.grab())
            overlay.setGeometry(self.rect())
            overlay.show()
        old = self.takeCentralWidget()
        if old is not None:
            old.deleteLater()
        self._build()
        self.go(key, animate=False)
        if overlay is not None:
            overlay.raise_()
            eff = QGraphicsOpacityEffect(overlay)
            overlay.setGraphicsEffect(eff)
            a = QPropertyAnimation(eff, b"opacity", overlay)
            a.setDuration(320)
            a.setStartValue(1.0)
            a.setEndValue(0.0)
            a.finished.connect(overlay.deleteLater)
            a.start(QPropertyAnimation.DeleteWhenStopped)
            self._xfade = a

    # ----------------------------------------------------------------- theme
    def _apply_theme(self) -> None:
        s = self.svc.settings
        tk.set_scale(s.ui_scale, screen_height())
        tk.set_theme(s.theme_mode, s.accent, system_is_dark(self.app))
        anim.set_enabled(s.animations)
        self.app.setPalette(native_palette())
        self.app.setStyleSheet(tk.stylesheet())
        self.tips.bubble.restyle()
        if hasattr(self, "tray"):
            self.tray.setIcon(_icon())
            self.setWindowIcon(_icon())

    def _set_theme_mode(self, mode: str) -> None:
        if mode == self.svc.settings.theme_mode:
            return
        self._setting("theme_mode", mode)
        self._apply_theme()
        self._rebuild()

    def _set_accent(self, name: str) -> None:
        self._setting("accent", name)
        self._apply_theme()
        self._rebuild()

    def _set_scale(self, percent: int) -> None:
        self._setting("ui_scale", percent)
        self._apply_theme()
        self.setMinimumSize(u(1100), u(720))
        self._rebuild()

    def _system_theme_changed(self, *_a) -> None:
        if self.svc.settings.theme_mode == "system":
            self._apply_theme()
            self._rebuild()

    def _reset_all(self) -> None:
        self._apply_theme()
        self._apply_monitoring(self.svc.settings.real_time_monitoring)
        self._rebuild("settings")
        toast("All settings restored to their defaults", "ok")

    # -------------------------------------------------------------- navigation
    def go(self, key: str, animate: bool = True) -> None:
        if key not in self.factories:
            return
        with span(f"navigate:{key}"):
            self.current_key = key
            self.sidebar.select(key)
            scr = self.screen(key)
            sub = self.SUBTITLES.get(key, self.sampler.static.hostname or "This PC")
            self.header.set_page(self.NAV_TITLES[key], sub, back=key in self.BACK)
            self.pages.setCurrentWidget(scr)        # instant: no opacity effect over a whole page (it forces offscreen re-rendering)
            self.sampler.demand = set(scr.needs)    # expensive sensors only run while a screen shows them
            scr.refresh()                           # data loads on a worker thread; this returns immediately
            scr.update_live()

    def investigate_at(self, ts) -> None:
        self.screen("investigate").prefill(ts)
        self.go("investigate")

    def timeline_at(self, ts) -> None:
        self.go("timeline")
        self.screen("timeline").show_at(ts)

    def timeline_search(self, text: str) -> None:
        self.go("timeline")
        self.screen("timeline").set_search(text)

    def search_for(self, query: str) -> None:
        self._remember_search(query)
        self.go("search")
        self.screen("search").run(query)

    def open_hit(self, hit) -> None:
        page = {"application": "software", "service": "services", "startup": "startup", "driver": "drivers",
                "network_adapter": "netconfig", "network_config": "netconfig", "snapshot": "snapshots"}.get(hit.kind)
        if page:
            self.go(page)
            scr = self.screen(page)
            if hasattr(scr, "search") and hasattr(scr.search, "setText"):
                scr.search.setText(hit.title)
        else:
            self.timeline_search(hit.title[:40])

    def _recents(self) -> list[str]:
        try:
            return json.loads(self.svc.repo.get_meta("recent_searches", "[]") or "[]")
        except ValueError:
            return []

    def _remember_search(self, q: str) -> None:
        items = [q] + [x for x in self._recents() if x.lower() != q.lower()]
        self.svc.repo.set_meta("recent_searches", json.dumps(items[:8]))
        self.header.search.set_recent(items)

    # ---------------------------------------------------------------- settings
    def _setting(self, attr: str, value) -> None:
        setattr(self.svc.settings, attr, value)
        self.svc.settings.validate().save()
        if attr == "real_time_monitoring":
            self._apply_monitoring(value)

    def _apply_monitoring(self, on: bool) -> None:
        if on:
            self.sampler.start()
            self.fast.start()
        else:
            self.sampler.stop()
            self.fast.stop()

    def _tooltips(self, on: bool) -> None:
        self.tips.set_enabled(on)
        self._setting("tooltip_mode", on)
        if on:
            self.tips.announce(self.header.toggle.mapToGlobal(QPoint(-u(340), u(54))))

    def _set_tooltips_from_settings(self, on: bool) -> None:
        self.tips.set_enabled(on)
        tg = self.header.toggle
        tg.blockSignals(True)
        tg.setChecked(on)
        tg.blockSignals(False)
        self.header.tip._set(on)

    # --------------------------------------------------------------- ticks/tray
    def _update_badges(self) -> None:
        n = self.svc.unreviewed_count()
        self.sidebar.set_badge("whatchanged", str(n) if n else "")

    def _visible_to_user(self) -> bool:
        return self.isVisible() and not self.isMinimized()

    def _tick_fast(self) -> None:
        active = self._visible_to_user()
        self.sampler.paused = not active           # hidden in the tray / minimised: stop sampling entirely
        if not active:
            return
        scr = self.screens.get(self.current_key)
        if scr:
            scr.update_live()

    def _tick_slow(self) -> None:
        self._update_badges()
        scr = self.screens.get(self.current_key)
        if scr and self.current_key not in ("investigate", "settings", "search"):
            scr.refresh()
        self._notify()

    def _tray(self) -> None:
        self.tray = QSystemTrayIcon(_icon(), self)
        menu = QMenu()
        a1, a2 = QAction("Open Rewind", self), QAction("Quit", self)
        a1.triggered.connect(self._show)
        a2.triggered.connect(self._quit)
        menu.addAction(a1)
        menu.addAction(a2)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda r: self._show() if r == QSystemTrayIcon.Trigger else None)
        self.tray.setToolTip("Rewind is monitoring")
        self.tray.show()

    def _test_notification(self) -> None:
        self.tray.showMessage("Rewind", "Notifications are working. You will only be notified about important changes.",
                              QSystemTrayIcon.Information, 6000)

    def _quit(self) -> None:
        self._quitting = True
        self._save_geometry()
        self.sampler.stop()
        self.app.quit()

    def _show(self) -> None:
        self.showNormal() if not self.isMaximized() else self.showMaximized()
        self.raise_()
        self.activateWindow()

    def _notify(self) -> None:
        """Only high-significance changes ever raise a notification."""
        s = self.svc.settings
        mx = self.svc.conn.execute("SELECT COALESCE(MAX(id),0) FROM changes").fetchone()[0]
        floor = max(Severity.from_name(s.notify_min_severity), Severity.MEDIUM)
        new = self.svc.repo.changes_after_id(self._last_notified, int(floor)) if s.notifications else []
        self._last_notified = max(self._last_notified, mx)
        if new:
            top = max(new, key=lambda c: c.severity)
            self.tray.showMessage("Rewind: important change", top.semantic_text + (f" (+{len(new) - 1} more)" if len(new) > 1 else ""),
                                  QSystemTrayIcon.Information, 8000)

    # ----------------------------------------------------------------- closing
    def _save_geometry(self) -> None:
        s = self.svc.settings
        s.window_state = "max" if self.isMaximized() else "normal"
        if not self.isMaximized() and not self.isFullScreen():
            s.window_geometry = bytes(self.saveGeometry().toHex()).decode()
        try:
            s.validate().save()
        except OSError:
            pass

    def closeEvent(self, ev) -> None:
        self._save_geometry()
        if not self._quitting and self.tray.isVisible():
            self.hide()
            if not self._hint_shown:
                self._hint_shown = True
                self.tray.showMessage("Rewind is still running", "Open it again from the tray icon. Right-click the icon → Quit to exit.",
                                      QSystemTrayIcon.Information, 5000)
            ev.ignore()
        else:
            self.sampler.stop()
            ev.accept()


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    setup_logging(paths.log_dir())
    app = QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)
    # The GUI's own connection waits at most 1.5 s for the monitor's write lock; workers use clones (3 s)
    svc = RewindService(simulation="--sim" in argv, busy_ms=1500)
    Aio.init(svc)
    tips = TooltipEngine()
    app.installEventFilter(tips)
    win = MainWindow(svc, app, tips)
    if svc.settings.window_state == "max":
        win.showMaximized()
    else:
        win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
