"""Home, My PC, hardware detail pages and the Investigations screen (layouts follow the reference screens)."""
from __future__ import annotations

from datetime import timedelta

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QFrame, QGridLayout, QHBoxLayout, QVBoxLayout, QWidget, QMessageBox

from rewind.core.clock import fmt_local, utcnow
from rewind.services.hardware import fmt_bytes, fmt_rate
from rewind.ui import tokens as tk
from rewind.ui.kit import (
    Panel,
    AreaChart,
    ArrowButton,
    Card,
    Chevron,
    Chip,
    Gauge,
    KeyValueList,
    PrimaryButton,
    StatusLine,
    Text,
    Toggle,
    ValueBar,
    status_for,
)
from rewind.ui.tokens import u


def explain(w: QWidget, text: str) -> QWidget:
    w.setProperty("explain", text)
    return w


class Screen(QWidget):
    title = ""
    subtitle: str | None = None
    back_to: str | None = None
    needs: frozenset = frozenset()   # live sensors this screen wants: "gpu", "temp", "procs" (sampler is demand-driven)
    _gen = 0

    def load(self, fetch, render, state=None, label: str = "load") -> None:
        """Run `fetch(svc)` on a worker thread (own DB connection) and `render(result)` on the GUI thread.
        A generation token drops stale results when the user navigates or filters again before a load finishes."""
        import logging

        from rewind.ui.aio import run_query

        self._gen += 1
        gen = self._gen
        if state is not None:
            state.show_loading()

        def ok(result):
            if gen != self._gen:
                return
            try:
                if state is not None:
                    state.show_content()
                render(result)
            except RuntimeError:  # the screen was destroyed by a theme rebuild while loading
                pass

        def err(exc):
            logging.getLogger("rewind.ui").error("%s failed: %s", label, exc)
            if gen != self._gen:
                return
            try:
                if state is not None:
                    state.show_error(str(exc), lambda: self.load(fetch, render, state, label))
            except RuntimeError:
                pass

        run_query(fetch, ok, err, f"{type(self).__name__}.{label}")

    def refresh(self) -> None:
        """Slow data (database)."""

    def update_live(self) -> None:
        """Fast data (hardware sampler)."""

    def restyle(self) -> None:
        for w in self.findChildren(Text):
            w.restyle()
        for cls in (Chip, ArrowButton):
            for w in self.findChildren(cls):
                w.restyle()

        self.update()


class Strip(QFrame):
    """The slim darker chevron column at the right edge of dashboard tiles."""

    def __init__(self):
        super().__init__()
        self.setFixedWidth(u(58))
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addStretch()
        lay.addWidget(Chevron("right", 26), alignment=Qt.AlignHCenter)
        lay.addStretch()

    def paintEvent(self, ev):
        from PySide6.QtGui import QPainter, QPainterPath
        from rewind.ui.tokens import C

        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = u(28)
        path = QPainterPath()
        path.addRoundedRect(self.rect().adjusted(-r, 0, 0, 0), r, r)
        col = C(tk.T.text)
        col.setAlphaF(0.045 if tk.T.dark else 0.05)
        p.fillPath(path, col)


# ------------------------------------------------------------------- Home

class MetricTile(Card):
    def __init__(self, title: str, sub: str, gauge: bool, on_click):
        super().__init__(28, clickable=True)
        self.clicked.connect(on_click)
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        body = QVBoxLayout()
        body.setContentsMargins(u(26), u(24), u(22), u(22))
        top = QHBoxLayout()
        col = QVBoxLayout()
        col.setSpacing(u(4))
        self.title = Text(title, 30, 700)
        self.sub = Text(sub, 16, 400, "text2")
        self.status = StatusLine("--", "muted")
        col.addWidget(self.title)
        col.addWidget(self.sub)
        col.addSpacing(u(8))
        col.addWidget(self.status)
        top.addLayout(col, 1)
        self.gauge = Gauge(150, 11) if gauge else None
        if self.gauge:
            top.addWidget(self.gauge, alignment=Qt.AlignTop)
        body.addLayout(top)
        body.addStretch()
        self.bar = ValueBar("Utilization")
        body.addWidget(self.bar)
        root.addLayout(body, 1)
        root.addWidget(Strip())

    def set(self, util: float | None, gauge_frac=None, gauge_text=None, gauge_unit=None, sub=None) -> None:
        txt, role = status_for(util)
        self.status.set(txt, role)
        self.bar.set((util or 0) / 100, f"{util:.0f}%" if util is not None else "--")
        if sub:
            self.sub.setText(sub)
        if self.gauge and gauge_frac is not None:
            self.gauge.set(gauge_frac, gauge_text, gauge_unit)


class NetworkTile(Card):
    def __init__(self, on_click):
        super().__init__(28, clickable=True)
        self.clicked.connect(on_click)
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        body = QVBoxLayout()
        body.setContentsMargins(u(26), u(24), u(22), u(0))
        top = QHBoxLayout()
        col = QVBoxLayout()
        col.setSpacing(u(4))
        col.addWidget(Text("Network", 30, 700))
        self.name = Text("Network", 16, 400, "text2")
        self.status = StatusLine("--", "muted")
        col.addWidget(self.name)
        col.addSpacing(u(8))
        col.addWidget(self.status)
        top.addLayout(col, 1)
        self.rates = Text("↑ 0 B/s    ↓ 0 B/s", 16, 600)
        top.addWidget(self.rates, alignment=Qt.AlignTop | Qt.AlignRight)
        body.addLayout(top)
        self.chart = AreaChart("purple")
        body.addWidget(self.chart, 1)
        root.addLayout(body, 1)
        root.addWidget(Strip())

    def set(self, up: float, down: float, hist: list[float], name: str, connected: bool) -> None:
        self.rates.setText(f"↑ {fmt_rate(up)}    ↓ {fmt_rate(down)}")
        self.status.set("Connected" if connected else "Disconnected", "green" if connected else "red")
        self.name.setText(name)
        self.chart.set_values(hist)


class WelcomeCard(Card):
    def __init__(self, user: str, on_mypc):
        super().__init__(30, deep=True, art="tunnel")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(u(26), u(24), u(26), u(24))
        lay.addWidget(Text("Welcome back", 24, 400, "text2"))
        lay.addWidget(Text(user.capitalize() or "there", 64, 700))
        lay.addStretch()
        self.rows: dict[str, StatusLine] = {}
        self.subs: dict[str, Text] = {}
        bottom = QHBoxLayout()
        col = QVBoxLayout()
        col.setSpacing(u(8))
        for key, name in (("temp", "Temperatures"), ("health", "Health"), ("stab", "Stability"), ("chg", "Changes")):
            line = StatusLine(name, "green", 21, 700)
            sub = Text("", 16, 400, "text2")
            sub.setContentsMargins(u(30), 0, 0, 0)
            col.addWidget(line)
            col.addWidget(sub)
            self.rows[key], self.subs[key] = line, sub
        bottom.addLayout(col, 1)
        btn = ArrowButton("My PC")
        btn.clicked.connect(on_mypc)
        right = QVBoxLayout()
        right.addStretch()
        self.cta = PrimaryButton("")
        self.cta.hide()
        right.addWidget(self.cta)
        right.addWidget(btn)
        bottom.addLayout(right)
        lay.addLayout(bottom)

    def set(self, key: str, sub: str, role: str) -> None:
        self.rows[key].dot.set_role(role)
        self.subs[key].setText(sub)


class ActionCard(Card):
    def __init__(self, title: str, sub: str, art: str, button: str, on_click):
        super().__init__(28, deep=True, art=art)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(u(24), u(22), u(24), u(22))
        lay.setSpacing(u(2))
        lay.addWidget(Text(title, 30, 700))
        lay.addWidget(Text(sub, 16, 400, "text2"))
        lay.addSpacing(u(6))
        self.status = StatusLine("--", "green", 20, 700)
        lay.addWidget(self.status)
        lay.addStretch()
        btn = ArrowButton(button)
        btn.clicked.connect(on_click)
        lay.addWidget(btn, alignment=Qt.AlignLeft)


class SettingsCard(Card):
    def __init__(self, settings, on_change, on_all):
        super().__init__(28, deep=False)
        self.settings = settings
        lay = QVBoxLayout(self)
        lay.setContentsMargins(u(28), u(24), u(28), u(22))
        lay.setSpacing(u(10))
        lay.addWidget(Text("Platform Settings", 32, 700))
        lay.addSpacing(u(6))
        self._section(lay, "GENERAL PREFERENCES", [
            ("App Notifications", "notifications"),
            ("Take a snapshot automatically when changes are detected", "event_triggers"),
            ("Default to 'My PC' when opening", "default_my_pc"),
        ], on_change)
        lay.addSpacing(u(6))
        self._section(lay, "SYSTEM TRACKING SETTINGS", [
            ("Real-Time Monitoring", "real_time_monitoring"),
            ("Performance Logs", "performance_logs"),
        ], on_change)
        lay.addStretch()
        btn = ArrowButton("All Settings")
        btn.clicked.connect(on_all)
        lay.addWidget(btn)

    def _section(self, lay, caption, rows, on_change):
        lay.addWidget(Text(caption, 14, 500, "muted"))
        for text, attr in rows:
            row = QHBoxLayout()
            row.addWidget(Text(text, 18, 500, wrap=True), 1)
            tg = Toggle(bool(getattr(self.settings, attr)))
            tg.setAccessibleName(text)
            explain(tg, ({"notifications": "Show a desktop notification when an important change is detected.",
                          "event_triggers": "Take a snapshot as soon as Windows reports an install, service or network change, instead of waiting for the next scheduled one.",
                          "default_my_pc": "Open Rewind on the My PC screen. Off opens What Changed.",
                          "real_time_monitoring": "Update the live gauges and charts every second. Off saves a little CPU.",
                          "performance_logs": "Record CPU, memory and process usage with each snapshot. These power the Health History and correlation scores."}[attr]))
            tg.toggled.connect(lambda on, a=attr: on_change(a, on))
            row.addWidget(tg)
            lay.addLayout(row)


class HomeScreen(Screen):
    title = "Home"
    needs = frozenset({"gpu", "temp"})

    def __init__(self, svc, sampler, nav, on_setting):
        super().__init__()
        self.svc, self.sampler, self.nav = svc, sampler, nav
        self._busy = False
        g = QGridLayout(self)
        g.setContentsMargins(0, 0, 0, 0)
        g.setSpacing(u(22))
        user = sampler.static.username or __import__("getpass").getuser()
        self.welcome = WelcomeCard(user, lambda: nav("mypc"))
        self.cpu = MetricTile("Processor", "", True, lambda: nav("cpu"))
        self.gpu = MetricTile("Video Card", "", True, lambda: nav("gpu"))
        self.ram = MetricTile("RAM", "", False, lambda: nav("ram"))
        self.disk = MetricTile("Storage", "", False, lambda: nav("storage"))
        self.net = NetworkTile(lambda: nav("net"))
        self.analyzer = ActionCard("Change Analyzer", "What-changed analysis", "dots-grid", "Analyze", lambda: nav("whatchanged"))
        self.invest = ActionCard("Investigation", "Find related changes in 1 click", "dots-orange", "Investigate", lambda: nav("investigate"))
        self.health = ActionCard("Snapshot Center", "Browse and compare past system state", "dots-wave", "Snapshots", lambda: nav("snapshots"))
        self.reports = ActionCard("Reports", "Export a system change report", "dots-grid", "Reports", lambda: nav("reports"))
        self.settings_card = SettingsCard(svc.settings, on_setting, lambda: nav("settings"))
        g.addWidget(self.welcome, 0, 0, 2, 1)
        g.addWidget(self.cpu, 0, 1)
        g.addWidget(self.gpu, 1, 1)
        g.addWidget(self.ram, 0, 2)
        g.addWidget(self.disk, 0, 3)
        g.addWidget(self.net, 1, 2, 1, 2)
        g.addWidget(self.analyzer, 2, 0)
        g.addWidget(self.invest, 2, 1)
        g.addWidget(self.settings_card, 2, 2, 2, 2)
        g.addWidget(self.health, 3, 0)
        g.addWidget(self.reports, 3, 1)
        for c, s in enumerate((520, 538, 295, 297)):
            g.setColumnStretch(c, s)
        for r, s in enumerate((230, 235, 225, 215)):
            g.setRowStretch(r, s)
        for w, tip in ((self.cpu, "Processor load right now. Click for details."), (self.ram, "How much memory is in use."),
                       (self.disk, "Space used on the system drive."), (self.net, "Live upload and download speed."),
                       (self.gpu, "Graphics card load (NVIDIA cards report temperature)."),
                       (self.analyzer, "Shows what changed on this PC since a chosen time."),
                       (self.invest, "Pick a problem and a time; Rewind ranks related changes."),
                       (self.settings_card, "Preferences for Rewind itself.")):
            explain(w, tip)

    def update_live(self) -> None:
        lv, st = self.sampler.live, self.sampler.static
        temp = lv.cpu_temp_c
        self.cpu.set(lv.cpu_pct, (temp or lv.cpu_pct) / 100 if temp else lv.cpu_pct / 100,
                     f"{temp:.0f}" if temp else f"{lv.cpu_pct:.0f}", "Celsius" if temp else "% load", st.cpu_name)
        self.cpu.gauge.suffix = "°" if temp else "%"
        g = lv.gpu_pct
        self.gpu.set(g, (lv.gpu_temp_c or 0) / 100 if lv.gpu_temp_c else (g or 0) / 100,
                     f"{lv.gpu_temp_c:.0f}" if lv.gpu_temp_c else (f"{g:.0f}" if g is not None else "--"),
                     "Celsius" if lv.gpu_temp_c else "% load", lv.gpu_name or st.gpu_name or "No GPU data")
        self.gpu.gauge.suffix = "°" if lv.gpu_temp_c else "%"
        self.ram.set(lv.mem_pct, sub=st.ram_desc)
        self.disk.set(lv.disk_pct, sub=f"{fmt_bytes(lv.disk_used)} of {fmt_bytes(lv.disk_total)}")
        self.net.set(lv.net_up_bps, lv.net_down_bps, list(self.sampler.net_down_hist), self.sampler.selected_adapter or "All adapters", True)

    def refresh(self) -> None:
        def fetch(svc):
            stt = svc.status()
            crashes = len(svc.repo.events_between(utcnow() - timedelta(days=7), utcnow(), ("unexpected_shutdown", "display_driver_reset")))
            return {"stt": stt, "crashes": crashes, "runs": svc.repo.list_investigations(1), "snaps": len(svc.snapshots(500)),
                    "reports": len(svc.reports()), "running": svc.monitor_running()}

        self.load(fetch, self._render, None, "home")

    def _render(self, d) -> None:
        stt, lv = d["stt"], self.sampler.live
        self.welcome.set("temp", "Optimal" if lv.cpu_pct < 85 else "High CPU load", "green" if lv.cpu_pct < 85 else "amber")
        ls = stt["last_full_snapshot"]
        self.welcome.set("health", f"Last full snapshot {fmt_local(ls, '%d %b %H:%M')}" if ls else "No snapshot yet",
                         "green" if ls and stt["last_full_status"] == "complete" else "amber")
        crashes = d["crashes"]
        self.welcome.set("stab", "No recent crashes" if not crashes else f"{crashes} crash/reset event(s) this week", "green" if not crashes else "red")
        n = stt["significant_today"]
        self.welcome.set("chg", "No important changes today" if not n else f"{n} important change(s) today", "green" if not n else "red")
        self._cta(stt, d["running"])
        runs = d["runs"]
        self.analyzer.status.set("Run recently" if runs else "Not run yet", "green" if runs else "muted")
        self.invest.status.set("Ready", "green")
        self.health.status.set(f"{d['snaps']} snapshots" if d["snaps"] else "No snapshots", "green" if d["snaps"] else "amber")
        self.reports.status.set(f"{d['reports']} report(s)" if d["reports"] else "None yet", "green" if d["reports"] else "muted")

    def _cta(self, stt: dict, running: bool = True) -> None:
        cta = self.welcome.cta
        try:
            cta.clicked.disconnect()
        except (TypeError, RuntimeError):
            pass
        if self._busy:
            return
        if not stt["snapshot_count"]:
            cta.setText("Take your first snapshot")
            cta.clicked.connect(self._first_snapshot)
            cta.show()
        elif not running and not stt["simulation"]:
            cta.setText("Start monitoring")
            cta.clicked.connect(self._start_monitor)
            cta.show()
        else:
            cta.hide()

    def _first_snapshot(self) -> None:
        from rewind.ui.background import snapshot_in_background

        from rewind.ui.controls import toast

        self._busy = True
        self.welcome.cta.setText("Taking snapshot…")
        self.welcome.cta.set_busy(True)

        def done(out, err):
            self._busy = False
            self.welcome.cta.set_busy(False)
            if err:
                QMessageBox.warning(self, "Rewind", f"The snapshot failed: {err}")
            else:
                toast(f"Baseline recorded ({out.status}). Rewind now tracks changes from here.", "ok", 4200)
            self.refresh()

        snapshot_in_background(self.svc, "full", done, self)

    def _start_monitor(self) -> None:
        try:
            from rewind.ui.controls import toast

            self.svc.start_monitor()
            toast("Monitor started - it keeps running after you close this window", "ok", 3800)
        except Exception as exc:
            QMessageBox.warning(self, "Rewind", f"Could not start the monitor: {exc}")
        self.refresh()


# ---------------------------------------------------------------- My PC

class SummaryCard(Card):
    def __init__(self, title: str, kind: str, on_click):
        super().__init__(30, clickable=True)
        self.clicked.connect(on_click)
        self.kind = kind
        lay = QHBoxLayout(self)
        lay.setContentsMargins(u(28), u(24), u(28), u(24))
        left = QVBoxLayout()
        left.setSpacing(u(6))
        head = QHBoxLayout()
        head.addWidget(Text(title, 28, 700))
        self.status = StatusLine("--", "muted", 17, 600)
        head.addWidget(self.status)
        head.addStretch()
        left.addLayout(head)
        self.sub = Text("", 15, 400, "text2")
        left.addWidget(self.sub)
        left.addSpacing(u(8))
        self.bar1 = ValueBar("Utilization", 15)
        self.bar2 = ValueBar("Speed", 15)
        left.addWidget(self.bar1)
        left.addWidget(self.bar2)
        left.addStretch()
        self.pill = Text("", 15, 600)
        left.addWidget(self.pill, alignment=Qt.AlignLeft)
        lay.addLayout(left, 1)
        self.gauge = Gauge(190, 13, "Utilized", "%", 36, 15)
        lay.addWidget(self.gauge, alignment=Qt.AlignVCenter)


class MyPCScreen(Screen):
    title, subtitle = "My PC", "Simple View"
    needs = frozenset({"gpu", "temp"})

    def __init__(self, svc, sampler, nav):
        super().__init__()
        self.sampler = sampler
        g = QGridLayout(self)
        g.setContentsMargins(0, 0, 0, 0)
        g.setSpacing(u(22))
        self.cpu = SummaryCard("Processor", "cpu", lambda: nav("cpu"))
        self.gpu = SummaryCard("Video Card", "gpu", lambda: nav("gpu"))
        self.ram = SummaryCard("RAM", "ram", lambda: nav("ram"))
        self.disk = SummaryCard("Storage", "disk", lambda: nav("storage"))
        self.net = Card(30, clickable=True)
        self.net.clicked.connect(lambda: nav("net"))
        nl = QVBoxLayout(self.net)
        nl.setContentsMargins(u(28), u(24), u(28), u(24))
        head = QHBoxLayout()
        head.addWidget(Text("Network", 28, 700))
        self.net_status = StatusLine("Connected", "green", 17, 600)
        head.addWidget(self.net_status)
        head.addStretch()
        self.adapter = QComboBox()
        self.adapter.currentTextChanged.connect(self._adapter)
        head.addWidget(self.adapter)
        nl.addLayout(head)
        self.chart = AreaChart("purple")
        nl.addWidget(self.chart, 1)
        grid = QGridLayout()
        self.cells = {}
        for i, (k, name) in enumerate((("up", "↑ Uploading"), ("uph", "↑ Uploaded last hour"), ("down", "↓ Downloading"), ("downh", "↓ Downloaded last hour"))):
            cell = Panel(14)
            cl = QHBoxLayout(cell)
            cl.setContentsMargins(u(16), u(12), u(16), u(12))
            cl.addWidget(Text(name, 15, 400, "text2"))
            cl.addStretch()
            v = Text("--", 15, 700)
            cl.addWidget(v)
            self.cells[k] = v
            grid.addWidget(cell, i % 2, i // 2)
        nl.addLayout(grid)
        g.addWidget(self.cpu, 0, 0)
        g.addWidget(self.gpu, 0, 1)
        g.addWidget(self.ram, 1, 0)
        g.addWidget(self.disk, 1, 1)
        g.addWidget(self.net, 2, 0)
        g.setRowStretch(0, 1)
        g.setRowStretch(1, 1)
        g.setRowStretch(2, 1)
        g.setColumnStretch(0, 1)
        g.setColumnStretch(1, 1)
        self._filled = False

    def _adapter(self, name: str) -> None:
        self.sampler.selected_adapter = None if name in ("", "All adapters") else name

    def update_live(self) -> None:
        lv, st = self.sampler.live, self.sampler.static
        if not self._filled and st.adapters:
            self.adapter.blockSignals(True)
            self.adapter.addItems(["All adapters"] + st.adapters)
            self.adapter.blockSignals(False)
            self._filled = True
        def fill(card, util, sub, b1, b2, pill, gauge):
            txt, role = status_for(util)
            card.status.set(txt, role)
            card.sub.setText(sub)
            card.bar1.set((util or 0) / 100, f"{util:.0f}%" if util is not None else "--")
            card.bar2.name = b2[0]
            card.bar2.set(b2[1], b2[2])
            card.pill.setText(pill)
            card.gauge.set((gauge if gauge is not None else 0) / 100, f"{gauge:.0f}" if gauge is not None else "--")
        mhz = lv.cpu_mhz or 0
        base = st.base_mhz or max(mhz, 1)
        fill(self.cpu, lv.cpu_pct, st.cpu_name, None, ("Speed", min(1, mhz / base), f"{mhz / 1000:.2f} GHz"),
             f"Temperature  {lv.cpu_temp_c:.0f}°C" if lv.cpu_temp_c else "Temperature  not exposed by Windows", lv.cpu_pct)
        fill(self.gpu, lv.gpu_pct, lv.gpu_name or st.gpu_name or "No GPU data", None,
             ("Clock", min(1, (lv.gpu_clock_mhz or 0) / 3000), f"{(lv.gpu_clock_mhz or 0):.0f} MHz"),
             f"Memory Used  {lv.gpu_mem_pct:.0f}%" if lv.gpu_mem_pct is not None else "Memory Used  --", lv.gpu_pct)
        fill(self.ram, lv.mem_pct, st.ram_desc, None, ("RAM Used", lv.mem_pct / 100, fmt_bytes(lv.mem_used)),
             f"Available  {fmt_bytes(lv.mem_available)}", lv.mem_pct)
        fill(self.disk, lv.disk_pct, f"{fmt_bytes(lv.disk_used)} of {fmt_bytes(lv.disk_total)}", None,
             ("Activity", min(1, (lv.disk_read_bps + lv.disk_write_bps) / (400 * 2**20)), fmt_rate(lv.disk_read_bps + lv.disk_write_bps)),
             f"↑ Writing {fmt_rate(lv.disk_write_bps)}    ↓ Reading {fmt_rate(lv.disk_read_bps)}", lv.disk_pct)
        self.chart.set_values(list(self.sampler.net_down_hist))
        self.cells["up"].setText(fmt_rate(lv.net_up_bps))
        self.cells["down"].setText(fmt_rate(lv.net_down_bps))
        self.cells["uph"].setText(fmt_bytes(lv.net_sent_hour))
        self.cells["downh"].setText(fmt_bytes(lv.net_recv_hour))


# ----------------------------------------------------------- detail pages

DETAIL = {
    "cpu": ("My Processor", "Processor", ["Base speed", "Sockets", "Cores", "Logical Processors"], ("Utilization", "Clock Speed")),
    "gpu": ("My Video Card", "Video Card", ["Driver", "Memory used", "Core clock", "Temperature"], ("Utilization", "Memory")),
    "ram": ("My RAM", "RAM", ["Total Capacity", "Used", "Available", "Type / Speed"], ("Utilization", "Available")),
    "storage": ("My Storage", "Storage", ["Total Capacity", "Used", "Free", "Mount"], ("Utilization", "Activity")),
    "net": ("My Network", "Network", ["Uploading", "Downloading", "Uploaded (session)", "Downloaded (session)"], ("Upload", "Download")),
}


class DetailScreen(Screen):
    back_to = "mypc"

    def __init__(self, kind: str, svc, sampler, nav):
        super().__init__()
        self.kind, self.svc, self.sampler, self.nav = kind, svc, sampler, nav
        self.title, label, rows, (b1, b2) = DETAIL[kind]
        self.needs = {"cpu": frozenset({"procs", "temp"}), "ram": frozenset({"procs"}), "gpu": frozenset({"gpu"})}.get(kind, frozenset())
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(u(22))
        left = Card(30)
        ll = QVBoxLayout(left)
        ll.setContentsMargins(u(28), u(26), u(28), u(26))
        ll.setSpacing(u(18))
        top = QHBoxLayout()
        col = QVBoxLayout()
        col.addWidget(Text(label, 32, 700))
        self.sub = Text("", 16, 400, "text2")
        col.addWidget(self.sub)
        col.addStretch()
        top.addLayout(col, 1)
        self.gauge = Gauge(200, 14)
        top.addWidget(self.gauge)
        ll.addLayout(top)
        chips = QHBoxLayout()
        self.status_chip = Chip("Overall Status", "--", "muted")
        self.hist_chip = Chip("Recent changes", "--", "muted", chevron=True)
        self.hist_chip.clicked.connect(lambda: nav("timeline"))
        chips.addWidget(self.status_chip)
        chips.addWidget(self.hist_chip)
        ll.addLayout(chips)
        bars = Panel(26)
        bl = QVBoxLayout(bars)
        bl.setContentsMargins(u(26), u(22), u(26), u(22))
        self.bar1, self.bar2 = ValueBar(b1), ValueBar(b2)
        bl.addWidget(self.bar1)
        bl.addSpacing(u(10))
        bl.addWidget(self.bar2)
        ll.addWidget(bars)
        self.kv = KeyValueList(rows)
        ll.addWidget(self.kv)
        from rewind.ui.widgets import make_table

        self.procs = make_table(["Top processes", "CPU", "Memory"])
        self.procs.setMaximumHeight(u(300))
        self.procs.setVisible(kind in ("cpu", "ram"))
        ll.addWidget(self.procs)
        ll.addStretch()
        right = Card(30)
        rl = QVBoxLayout(right)
        rl.setContentsMargins(u(28), u(26), u(28), u(26))
        rl.addWidget(Text("Live View", 32, 700))
        self.chart = AreaChart("blue", grid=True, y_labels=True, vmax=100, bars=(kind == "cpu"))
        rl.addWidget(self.chart, 1)
        self.footer = Text("", 16, 400, "muted")
        rl.addWidget(self.footer)
        root.addWidget(left, 11)
        root.addWidget(right, 14)

    def update_live(self) -> None:
        lv, st, k, s = self.sampler.live, self.sampler.static, self.kind, self.sampler
        if k in ("cpu", "ram") and s.top_procs:
            from rewind.ui.widgets import fill_table

            order = sorted(s.top_procs, key=lambda r: -(r[1] if k == "cpu" else r[2]))[:6]
            fill_table(self.procs, [[n, f"{c:.1f}%", f"{m:.0f} MB"] for n, c, m in order])
        if k == "cpu":
            self.sub.setText(st.cpu_name)
            self.gauge.set(lv.cpu_pct / 100, f"{lv.cpu_pct:.0f}", "% load") if not lv.cpu_temp_c else self.gauge.set(lv.cpu_temp_c / 100, f"{lv.cpu_temp_c:.0f}", "Celsius")
            self._status(lv.cpu_pct)
            self.bar1.set(lv.cpu_pct / 100, f"{lv.cpu_pct:.0f}%")
            mhz = lv.cpu_mhz or 0
            self.bar2.set(min(1, mhz / (st.base_mhz or max(mhz, 1))), f"{mhz / 1000:.2f} GHz")
            self.kv.set("Base speed", f"{(st.base_mhz or 0) / 1000:.2f} GHz")
            self.kv.set("Sockets", str(st.sockets))
            self.kv.set("Cores", str(st.cores))
            self.kv.set("Logical Processors", str(st.logical))
            self.chart.set_values(list(s.cpu_hist), bars=_group(lv.cpu_per_core, 4))
            self.footer.setText("Bars: per-core load (grouped).  Line: total load, last 90 s.")
        elif k == "gpu":
            self.sub.setText(lv.gpu_name or st.gpu_name or "No GPU data")
            v = lv.gpu_temp_c
            self.gauge.set((v or lv.gpu_pct or 0) / 100, f"{v:.0f}" if v else (f"{lv.gpu_pct:.0f}" if lv.gpu_pct is not None else "--"), "Celsius" if v else "% load")
            self._status(lv.gpu_pct)
            self.bar1.set((lv.gpu_pct or 0) / 100, f"{lv.gpu_pct:.0f}%" if lv.gpu_pct is not None else "--")
            self.bar2.set((lv.gpu_mem_pct or 0) / 100, f"{lv.gpu_mem_pct:.0f}%" if lv.gpu_mem_pct is not None else "--")
            self.kv.set("Driver", st.gpu_driver or "--")
            self.kv.set("Memory used", f"{lv.gpu_mem_pct:.0f}%" if lv.gpu_mem_pct is not None else "--")
            self.kv.set("Core clock", f"{lv.gpu_clock_mhz:.0f} MHz" if lv.gpu_clock_mhz else "--")
            self.kv.set("Temperature", f"{v:.0f} °C" if v else "--")
            self.chart.set_values(list(s.gpu_hist))
            self.footer.setText("Detailed GPU sensors need an NVIDIA card with nvidia-smi installed." if lv.gpu_pct is None else "GPU load, last 90 s.")
        elif k == "ram":
            self.sub.setText(st.ram_desc)
            self.gauge.set(lv.mem_pct / 100, f"{lv.mem_pct:.0f}", "% used")
            self._status(lv.mem_pct)
            self.bar1.set(lv.mem_pct / 100, f"{lv.mem_pct:.0f}%")
            self.bar2.set(lv.mem_available / max(lv.mem_total, 1), fmt_bytes(lv.mem_available))
            self.kv.set("Total Capacity", fmt_bytes(lv.mem_total))
            self.kv.set("Used", fmt_bytes(lv.mem_used))
            self.kv.set("Available", fmt_bytes(lv.mem_available))
            self.kv.set("Type / Speed", st.ram_speed or "--")
            self.chart.set_values(list(s.mem_hist))
            self.footer.setText("Memory in use, last 90 s.")
        elif k == "storage":
            self.sub.setText(", ".join(st.disks) or "")
            self.gauge.set(lv.disk_pct / 100, f"{lv.disk_pct:.0f}", "% used")
            self._status(lv.disk_pct)
            self.bar1.set(lv.disk_pct / 100, f"{lv.disk_pct:.0f}%")
            act = lv.disk_read_bps + lv.disk_write_bps
            self.bar2.set(min(1, act / (400 * 2**20)), fmt_rate(act))
            self.kv.set("Total Capacity", fmt_bytes(lv.disk_total))
            self.kv.set("Used", fmt_bytes(lv.disk_used))
            self.kv.set("Free", fmt_bytes(lv.disk_total - lv.disk_used))
            self.kv.set("Mount", s.selected_disk or (st.disks[0] if st.disks else "--"))
            self.chart.set_values(list(s.disk_hist))
            self.footer.setText("Space used on the system drive, last 90 s.")
        else:
            self.sub.setText(s.selected_adapter or "All adapters")
            peak = max(max(s.net_down_hist, default=0), max(s.net_up_hist, default=0), 1)
            self.gauge.set(min(1, lv.net_down_bps / peak), fmt_rate(lv.net_down_bps).split()[0], fmt_rate(lv.net_down_bps).split()[-1])
            self.gauge.suffix = ""
            self.status_chip.line.set("Connected", "green")
            self.bar1.set(min(1, lv.net_up_bps / peak), fmt_rate(lv.net_up_bps))
            self.bar2.set(min(1, lv.net_down_bps / peak), fmt_rate(lv.net_down_bps))
            self.kv.set("Uploading", fmt_rate(lv.net_up_bps))
            self.kv.set("Downloading", fmt_rate(lv.net_down_bps))
            self.kv.set("Uploaded (session)", fmt_bytes(lv.net_sent_total))
            self.kv.set("Downloaded (session)", fmt_bytes(lv.net_recv_total))
            self.chart.vmax = peak * 1.15
            self.chart.set_values(list(s.net_down_hist))
            self.footer.setText("Download speed, last 90 s.")

    def _status(self, pct) -> None:
        txt, role = status_for(pct)
        self.status_chip.line.set(txt, role)

    def refresh(self) -> None:
        etype = {"cpu": "hardware", "gpu": "driver", "ram": "hardware", "storage": "storage_volume", "net": "network_config"}[self.kind]

        def fetch(svc):
            return len(svc.repo.changes_between(utcnow() - timedelta(days=7), utcnow(), entity_type=etype))

        def render(n):
            self.hist_chip.line.set(f"{n} in 7 days" if n else "None in 7 days", "amber" if n else "green")

        self.load(fetch, render, None, "detail_changes")


def _group(values: list[float], n: int) -> list[float]:
    if not values:
        return []
    size = max(1, len(values) // n)
    return [sum(values[i:i + size]) / len(values[i:i + size]) for i in range(0, len(values), size)][:n]
