"""Settings: every control is live (applied immediately, persisted, and read by the engine) and confirms with a toast."""
from __future__ import annotations

import sys

from PySide6.QtCore import QRectF, QTimer, Qt, Signal
from PySide6.QtGui import QPainter, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QMessageBox, QSlider, QStackedWidget, QVBoxLayout, QWidget

from rewind import __version__
from rewind.config.settings import Settings
from rewind.core import paths
from rewind.core.clock import fmt_local
from rewind.ui import tokens as tk
from rewind.ui.controls import Btn
from rewind.ui.icons import paint_icon
from rewind.ui.kit import Card, Text, Toggle
from rewind.ui.palettes import ACCENTS
from rewind.ui.parts import RangeTabs, scroll_area
from rewind.ui.screens import Screen
from rewind.ui.tokens import C, u


def _safe(fn, arg) -> None:
    try:
        fn(arg)
    except RuntimeError:  # widget destroyed by a theme rebuild while the query ran
        pass


class AccentPicker(QWidget):
    changed = Signal(str)

    def __init__(self, current: str):
        super().__init__()
        self.current, self._hover = current, -1
        self.names = list(ACCENTS)
        self.setFixedHeight(u(48))
        self.setFixedWidth(len(self.names) * u(50))
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Accent colour")

    def _idx(self, x: float) -> int:
        i = int(x // u(50))
        return i if 0 <= i < len(self.names) else -1

    def mouseMoveEvent(self, e):
        self._hover = self._idx(e.position().x())
        self.update()

    def leaveEvent(self, e):
        self._hover = -1
        self.update()

    def mouseReleaseEvent(self, e):
        i = self._idx(e.position().x())
        if i >= 0 and self.names[i] != self.current:
            self.current = self.names[i]
            self.update()
            self.changed.emit(self.current)

    def paintEvent(self, ev):
        t = tk.T
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        for i, name in enumerate(self.names):
            dark_hex, light_hex = ACCENTS[name]
            col = C(dark_hex if t.dark else light_hex)
            c = QRectF(i * u(50) + u(4), u(4), u(40), u(40))
            grow = u(2) if i == self._hover else 0
            c = c.adjusted(-grow, -grow, grow, grow)
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            p.drawEllipse(c)
            if name == self.current:
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(C(t.text), 2))
                p.drawEllipse(c.adjusted(-u(4), -u(4), u(4), u(4)))
                paint_icon(p, "check", c.adjusted(u(9), u(9), -u(9), -u(9)), C(t.on_accent), 2.4)


class SliderControl(QWidget):
    """Slider + live value readout. `applied(value)` fires shortly after the user stops moving it."""

    applied = Signal(int)

    def __init__(self, lo: int, hi: int, value: int, fmt, step: int = 1):
        super().__init__()
        self.fmt = fmt
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(u(14))
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(lo, hi)
        self.slider.setSingleStep(step)
        self.slider.setPageStep(step * 5)
        self.slider.setValue(value)
        self.slider.setFixedWidth(u(300))
        self.readout = Text(fmt(value), 16, 700)
        self.readout.setMinimumWidth(u(96))
        self.readout.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        lay.addWidget(self.slider)
        lay.addWidget(self.readout)
        self._t = QTimer(self, singleShot=True, interval=350)
        self._t.timeout.connect(lambda: self.applied.emit(self.slider.value()))
        self.slider.valueChanged.connect(lambda v: (self.readout.setText(fmt(v)), self._t.start()))

    def set_value(self, v: int) -> None:
        self.slider.blockSignals(True)
        self.slider.setValue(v)
        self.slider.blockSignals(False)
        self.readout.setText(self.fmt(v))


class SettingRow(QFrame):
    def __init__(self, title: str, desc: str, control: QWidget | None = None):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(u(4), u(12), u(4), u(12))
        lay.setSpacing(u(24))
        col = QVBoxLayout()
        col.setSpacing(u(2))
        col.addWidget(Text(title, 17, 600))
        col.addWidget(Text(desc, 14, 400, "muted", wrap=True))
        lay.addLayout(col, 1)
        if control is not None:
            lay.addWidget(control, alignment=Qt.AlignVCenter)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setPen(QPen(C(tk.T.divider), 1))
        p.drawLine(0, self.height() - 1, self.width(), self.height() - 1)


class Group(Card):
    def __init__(self, title: str, subtitle: str = ""):
        super().__init__(26)
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(u(26), u(20), u(26), u(10))
        self.lay.setSpacing(0)
        self.lay.addWidget(Text(title, 22, 700))
        if subtitle:
            self.lay.addWidget(Text(subtitle, 14, 400, "muted", wrap=True))
        self.lay.addSpacing(u(8))

    def row(self, title: str, desc: str, control: QWidget | None = None) -> SettingRow:
        r = SettingRow(title, desc, control)
        self.lay.addWidget(r)
        return r


class SettingsScreen(Screen):
    title = "Settings"

    def __init__(self, svc, ctx: dict):
        super().__init__()
        self.svc, self.ctx = svc, ctx
        s = svc.settings
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(u(14))
        self.tabs = RangeTabs([("Appearance", "0"), ("Monitoring", "1"), ("Notifications", "2"), ("Data & storage", "3"),
                               ("System", "4"), ("About", "5")], 0, size=16)
        lay.addWidget(self.tabs)
        self.stack = QStackedWidget()
        lay.addWidget(self.stack, 1)
        self.tabs.changed.connect(lambda k: self.stack.setCurrentIndex(int(k)))
        for build in (self._appearance, self._monitoring, self._notifications, self._data, self._system, self._about):
            inner = QWidget()
            il = QVBoxLayout(inner)
            il.setContentsMargins(0, 0, u(8), u(8))
            il.setSpacing(u(16))
            build(il)
            il.addStretch()
            self.stack.addWidget(scroll_area(inner))

    # -------------------------------------------------------------- helpers
    def _save(self, attr: str, value, toast: str | None = "Saved") -> None:
        setattr(self.svc.settings, attr, value)
        self.svc.settings.validate().save()
        if toast:
            self.ctx["toast"](toast, "ok")

    def _toggle(self, attr: str, on_change=None) -> Toggle:
        tg = Toggle(bool(getattr(self.svc.settings, attr)))
        tg.setAccessibleName(attr.replace("_", " "))
        tg.toggled.connect(lambda on: (self._save(attr, on, "Turned on" if on else "Turned off"), on_change and on_change(on)))
        return tg

    def _segmented(self, attr: str, options, current: str, convert=lambda v: v) -> RangeTabs:
        seg = RangeTabs(options, max(0, [k for _, k in options].index(current)) if current in [k for _, k in options] else 0, size=15)
        seg.changed.connect(lambda k: self._save(attr, convert(k)))
        return seg

    # ------------------------------------------------------------ appearance
    def _appearance(self, il: QVBoxLayout) -> None:
        s = self.svc.settings
        g = Group("Look and feel", "Changes apply instantly across every screen, dialog and control.")
        mode = RangeTabs([("Dark", "dark"), ("Light", "light"), ("Auto", "system")], ["dark", "light", "system"].index(s.theme_mode), 15)
        mode.changed.connect(self.ctx["set_theme_mode"])
        g.row("Theme", "Dark is the original Noir look. Light is a separate design, not an inversion. Auto follows Windows.", mode)
        acc = AccentPicker(s.accent)
        acc.changed.connect(self.ctx["set_accent"])
        g.row("Accent colour", "Used for the active menu item, buttons, switches, focus and charts highlights.", acc)
        scale = RangeTabs([("Auto", "0"), ("85%", "85"), ("100%", "100"), ("115%", "115"), ("130%", "130")],
                          [k for k in ("0", "85", "100", "115", "130")].index(str(s.ui_scale)) if str(s.ui_scale) in ("0", "85", "100", "115", "130") else 0, 15)
        scale.changed.connect(lambda k: self.ctx["set_scale"](int(k)))
        g.row("Interface size", "Auto picks a size for your screen. Larger values make text and controls bigger.", scale)
        g.row("Animations", "Smooth transitions, hover effects and expanding panels. Turn off for the snappiest, calmest UI.",
              self._toggle("animations", self.ctx["set_animations"]))
        il.addWidget(g)
        g2 = Group("Behaviour")
        g2.row("Opening screen", "Which screen Rewind shows when it starts.",
               self._segmented("default_my_pc", [("My PC", "1"), ("What Changed", "0")], "1" if s.default_my_pc else "0", lambda k: k == "1"))
        g2.row("Tooltip Mode", "Hover over anything to see a plain-language explanation. Also available in the header.",
               self._toggle("tooltip_mode", self.ctx["set_tooltips"]))
        il.addWidget(g2)

    # ------------------------------------------------------------ monitoring
    def _monitoring(self, il: QVBoxLayout) -> None:
        s = self.svc.settings
        g = Group("Background monitor", "The monitor keeps recording while this window is closed. Intervals apply to a running monitor within seconds.")
        self.mon_status = Text("", 15, 700)
        row = QHBoxLayout()
        row.setSpacing(u(12))
        row.addWidget(self.mon_status)
        self.btn_start = Btn("Start now", "primary", 15)
        self.btn_start.clicked.connect(self._start_monitor)
        row.addWidget(self.btn_start)
        holder = QWidget()
        holder.setLayout(row)
        g.row("Monitor status", "Whether the background watcher is running right now.", holder)
        self.autostart = Toggle(self.svc.autostart_enabled())
        self.autostart.toggled.connect(self._autostart)
        g.row("Start at sign-in", "Launch the monitor automatically when you sign in to Windows (per-user, no administrator needed).", self.autostart)
        il.addWidget(g)
        g2 = Group("What it records")
        fmt_min = lambda v: f"{v} min"
        light = SliderControl(1, 60, s.light_interval_minutes, fmt_min)
        light.applied.connect(lambda v: self._save("light_interval_minutes", v))
        g2.row("Light snapshot every", "Cheap checks: network settings, disk usage, CPU and memory.", light)
        full = SliderControl(10, 240, s.full_interval_minutes, fmt_min, 5)
        full.applied.connect(lambda v: self._save("full_interval_minutes", v))
        g2.row("Full snapshot every", "Everything: apps, services, startup, drivers, tasks, configuration.", full)
        g2.row("Snapshot on change", "Also snapshot right after Windows reports an install, service or network change.", self._toggle("event_triggers"))
        g2.row("Windows Event Log", "Use selected Event Log entries to time installs and measure boot duration precisely.",
               self._toggle("event_log_enabled"))
        g2.row("Performance logs", "Record CPU, memory and top-process usage with each snapshot (powers Health History and correlation).",
               self._toggle("performance_logs"))
        g2.row("Live gauges", "Update the live hardware gauges and charts every second.", self._toggle("real_time_monitoring", self.ctx["set_realtime"]))
        to = SliderControl(15, 300, s.collector_timeout_seconds, lambda v: f"{v} s", 5)
        to.applied.connect(lambda v: self._save("collector_timeout_seconds", v))
        g2.row("Collector time limit", "How long a single collector may run before it is marked as timed out.", to)
        il.addWidget(g2)

    def _start_monitor(self) -> None:
        try:
            self.svc.start_monitor()
            self.ctx["toast"]("Monitor started", "ok")
        except Exception as exc:
            self.ctx["toast"](f"Could not start the monitor: {exc}", "error", 5000)
        QTimer.singleShot(2500, self._sync)

    def _autostart(self, on: bool) -> None:
        try:
            self.svc.set_autostart(on)
            self.ctx["toast"]("Rewind will start at sign-in" if on else "Start at sign-in turned off", "ok")
        except Exception as exc:
            self.ctx["toast"](f"Could not change this: {exc}", "error", 5000)
            self.autostart.blockSignals(True)
            self.autostart.setChecked(not on)
            self.autostart.blockSignals(False)

    # ---------------------------------------------------------- notifications
    def _notifications(self, il: QVBoxLayout) -> None:
        s = self.svc.settings
        g = Group("Notifications", "Rewind never notifies for minor changes.")
        g.row("Desktop notifications", "Show a notification when an important change is detected.", self._toggle("notifications"))
        g.row("Minimum importance", "Only changes at or above this level can notify you.",
              self._segmented("notify_min_severity", [("Medium", "MEDIUM"), ("High", "HIGH"), ("Critical", "CRITICAL")], s.notify_min_severity))
        test = Btn("Send test", "secondary", 15, icon="bell")
        test.clicked.connect(self.ctx["test_notification"])
        g.row("Test", "Check that Windows shows Rewind's notifications.", test)
        il.addWidget(g)

    # ------------------------------------------------------------------ data
    def _data(self, il: QVBoxLayout) -> None:
        s = self.svc.settings
        g = Group("How long Rewind keeps history", "Older detail is summarised, then removed. Important changes are kept longest.")
        days = lambda v: f"{v} days"
        for attr, lo, hi, label, desc, step in (
            ("retention_detailed_days", 7, 365, "Detailed snapshots", "Full snapshot contents and fine-grained metrics.", 1),
            ("retention_aggregated_days", 30, 1095, "Summaries and events", "Hourly metrics, version history and Event Log entries.", 5),
            ("retention_major_days", 365, 3650, "Important changes (HIGH and above)", "The long-term record of significant changes.", 30),
        ):
            sc = SliderControl(lo, hi, getattr(s, attr), days, step)
            sc.applied.connect(lambda v, a=attr: (self._save(a, v), self._sync()))
            setattr(self, f"_sl_{attr}", sc)
            g.row(label, desc, sc)
        grp = SliderControl(60, 900, s.grouping_window_seconds, lambda v: f"{v // 60} min" if v % 60 == 0 else f"{v} s", 30)
        grp.applied.connect(lambda v: self._save("grouping_window_seconds", v))
        g.row("Group related changes within", "Changes this close together and sharing a name are folded into one activity (e.g. an install).", grp)
        il.addWidget(g)
        g2 = Group("Database")
        self.db_info = Text("", 15, 500, "text2", wrap=True)
        g2.lay.addWidget(self.db_info)
        row = QHBoxLayout()
        row.setSpacing(u(10))
        b1 = Btn("Apply retention now", "secondary", 15)
        b1.clicked.connect(self._retention)
        b2 = Btn("Compact database", "secondary", 15)
        b2.clicked.connect(self._vacuum)
        b3 = Btn("Open data folder", "ghost", 15, icon="folder")
        b3.clicked.connect(lambda: self.ctx["open_path"](paths.data_dir()))
        b4 = Btn("Open logs folder", "ghost", 15, icon="folder")
        b4.clicked.connect(lambda: self.ctx["open_path"](paths.log_dir()))
        for b in (b1, b2, b3, b4):
            row.addWidget(b)
        row.addStretch()
        g2.lay.addSpacing(u(8))
        g2.lay.addLayout(row)
        g2.lay.addSpacing(u(14))
        il.addWidget(g2)

    def _retention(self) -> None:
        from rewind.ui.aio import run_query

        def done(res):
            gone = res.get("snapshots_deleted", 0) + res.get("changes_deleted", 0) + res.get("events_deleted", 0)
            self.ctx["toast"](f"Retention applied - {gone} old record(s) removed", "ok")
            self._sync()

        self.ctx["toast"]("Applying retention…", "info", 1500)
        run_query(lambda w: w.run_retention(), lambda r: _safe(done, r), lambda e: _safe(lambda x: self.ctx["toast"](f"Retention failed: {x}", "error", 5000), e), "retention")

    def _vacuum(self) -> None:
        from rewind.ui.aio import run_query

        self.ctx["toast"]("Compacting database…", "info", 1500)
        run_query(lambda w: w.vacuum(), lambda r: _safe(lambda _x: (self.ctx["toast"]("Database compacted", "ok"), self._sync()), r),
                  lambda e: _safe(lambda x: self.ctx["toast"](f"Could not compact: {x}", "error", 5000), e), "vacuum")

    def _system(self, il: QVBoxLayout) -> None:
        g = Group("Diagnostics", "Checks every collector on this PC and explains anything that cannot run.")
        go = Btn("Open diagnostics", "primary", 16, icon="wrench")
        go.clicked.connect(lambda: self.ctx["go"]("diagnostics"))
        g.row("Self-check", "Has its own screen now, with a results table and JSON export.", go)
        il.addWidget(g)
        g2 = Group("Reset")
        reset = Btn("Reset all settings…", "secondary", 15)
        reset.clicked.connect(self._reset)
        g2.row("Restore defaults", "Puts every setting back to its default. Your recorded history is not touched.", reset)
        il.addWidget(g2)

    def _diagnostics(self) -> None:
        self.ctx["go"]("diagnostics")

    def _reset(self) -> None:
        if QMessageBox.question(self, "Reset settings", "Restore every setting to its default?") != QMessageBox.Yes:
            return
        fresh = Settings()
        for k, v in fresh.__dict__.items():
            setattr(self.svc.settings, k, v)
        self.svc.settings.validate().save()
        self.ctx["reset"]()

    # ----------------------------------------------------------------- about
    def _about(self, il: QVBoxLayout) -> None:
        g = Group("About Rewind", "Remember what changed.")
        for k, v in (("Version", __version__), ("Python", sys.version.split()[0]), ("Data folder", str(paths.data_dir())),
                     ("Database", str(self.svc.db_file)), ("Logs", str(paths.log_dir())), ("Settings file", str(paths.config_path()))):
            g.row(k, v)
        il.addWidget(g)
        g2 = Group("Keyboard shortcuts")
        for k, v in (("Ctrl + K", "Search"), ("F5", "Refresh the current screen"), ("Alt + ←", "Go back"),
                     ("Tab / ↑ ↓", "Move through the menu"), ("Enter / Space", "Open the focused item"), ("← →", "Collapse / expand a menu group")):
            g2.row(k, v)
        il.addWidget(g2)

    # ----------------------------------------------------------------- state
    def refresh(self) -> None:
        self._sync()

    def _sync(self) -> None:
        s = self.svc.settings
        for attr in ("retention_detailed_days", "retention_aggregated_days", "retention_major_days"):
            sc = getattr(self, f"_sl_{attr}", None)
            if sc:
                sc.set_value(getattr(s, attr))

        def fetch(svc):
            return svc.monitor_running(), svc.db_info(), svc.autostart_enabled()

        def render(res):
            running, i, auto = res
            self.mon_status.setText("● Running" if running else "● Not running")
            self.mon_status.set_role("green" if running else "amber")
            self.btn_start.setVisible(not running)
            self.db_info.setText(f"{i['size_bytes'] / 1e6:.1f} MB used · oldest snapshot {fmt_local(i['oldest_snapshot'])} · "
                                 + " · ".join(f"{v} {k.replace('_', ' ')}" for k, v in i["counts"].items()))
            self.autostart.blockSignals(True)
            self.autostart.setChecked(auto)
            self.autostart.blockSignals(False)

        self.load(fetch, render, None, "settings_sync")
