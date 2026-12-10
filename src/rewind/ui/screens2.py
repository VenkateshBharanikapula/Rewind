"""Health History and Boot History screens."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QPlainTextEdit, QVBoxLayout, QWidget

from rewind.core.clock import fmt_local, utcnow
from rewind.core.constants import Severity
from rewind.history.storage import RANGES
from rewind.ui.kit import ArrowButton, Card, LineChart, StatusLine, Text
from rewind.ui.parts import RangeTabs, clear_layout, scroll_area
from rewind.ui.screens import Screen
from rewind.ui.tokens import u


class HealthScreen(Screen):
    title = "Health History"

    METRIC_ROLE = {"cpu_usage_pct": "%", "mem_used_pct": "%", "process_count": "", "boot_duration_s": " s"}

    def __init__(self, svc):
        super().__init__()
        self.svc = svc
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(u(16))
        top = QHBoxLayout()
        top.addWidget(Text("Show", 18, 500, "muted"))
        self.tabs = RangeTabs([("24 hours", "24h"), ("7 days", "7d"), ("30 days", "30d"), ("90 days", "90d")], 1)
        self.tabs.changed.connect(lambda _k: self.refresh())
        top.addWidget(self.tabs, 1)
        lay.addLayout(top)
        note = Text("History is shown only to put changes in context: red lines mark important changes. Lines that rise after a marker are a correlation, not proof of cause.",
                    15, 400, "muted", wrap=True)
        lay.addWidget(note)
        self.inner = QWidget()
        self.grid = QVBoxLayout(self.inner)
        self.grid.setContentsMargins(0, 0, u(8), 0)
        self.grid.setSpacing(u(16))
        lay.addWidget(scroll_area(self.inner), 1)
        self.cards = {}

    def refresh(self) -> None:
        rk = self.tabs.current()

        def fetch(svc):
            now = utcnow()
            start = now - RANGES[rk]
            marks = [c.occurred_at for c in svc.repo.changes_between(start, now) if c.severity >= Severity.HIGH]
            storage = [(svc.storage_report(d, rk), svc.repo.metric_series(f"disk_used_gb:{d}", start, now)) for d in svc.storage_drives()]
            return now, start, marks, svc.health_series(rk), storage

        self.load(fetch, self._render, None, "health")

    def _render(self, res) -> None:
        now, start, marks, series, storage = res
        rk = self.tabs.current()
        clear_layout(self.grid)
        span = (now - start).total_seconds()
        markers = [(((m - start).total_seconds() / span), "red") for m in marks]
        labels = [fmt_local(start + (now - start) * i / 4, "%d %b %H:%M" if rk == "24h" else "%d %b") for i in range(5)]
        row = None
        for i, s in enumerate(series):
            if i % 2 == 0:
                row = QHBoxLayout()
                row.setSpacing(u(16))
                self.grid.addLayout(row)
            card = Card(26)
            cl = QVBoxLayout(card)
            cl.setContentsMargins(u(22), u(18), u(22), u(14))
            head = QHBoxLayout()
            head.addWidget(Text(s.label, 20, 700))
            head.addStretch()
            if s.points:
                d = s.delta or 0
                head.addWidget(Text(f"{s.last:.1f}{s.unit}   ({'+' if d >= 0 else ''}{d:.1f}{s.unit})", 18, 700,
                                    "green" if abs(d) < 0.01 * max(abs(s.first or 1), 1) else ("amber" if d > 0 else "blue")))
            cl.addLayout(head)
            chart = LineChart()
            chart.setMinimumHeight(u(190))
            chart.set_data([(((t - start).total_seconds() / span), v) for t, v in s.points], markers, labels,
                           max([v for _, v in s.points] + [1]) * 1.2, s.unit)
            cl.addWidget(chart)
            row.addWidget(card, 1)
        card = Card(26)
        cl = QVBoxLayout(card)
        cl.setContentsMargins(u(22), u(18), u(22), u(18))
        cl.addWidget(Text("Storage", 20, 700))
        if not storage:
            cl.addWidget(Text("No storage history yet. Rewind records disk usage with every snapshot.", 16, 400, "text2"))
        for rep, pts in storage:
            cl.addWidget(Text(rep.sentence, 17, 500, wrap=True))
            ch = LineChart()
            ch.setMinimumHeight(u(170))
            ch.set_data([(((t - start).total_seconds() / span), v) for t, v in pts], markers, labels, max([v for _, v in pts] + [1]) * 1.1, " GB")
            cl.addWidget(ch)
        self.grid.addWidget(card)
        self.grid.addStretch()

class BootScreen(Screen):
    title = "Boot History"

    def __init__(self, svc, on_timeline):
        super().__init__()
        self.svc = svc
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(u(22))
        left = Card(30)
        ll = QVBoxLayout(left)
        ll.setContentsMargins(u(24), u(22), u(24), u(22))
        ll.addWidget(Text("Boot duration", 26, 700))
        self.chart = LineChart()
        ll.addWidget(self.chart, 1)
        right = Card(30)
        rl = QVBoxLayout(right)
        rl.setContentsMargins(u(24), u(22), u(24), u(22))
        rl.setSpacing(u(14))
        rl.addWidget(Text("Assessment", 26, 700))
        self.status = StatusLine("--", "muted", 20, 700)
        rl.addWidget(self.status)
        nums = QHBoxLayout()
        self.latest = Text("--", 40, 700)
        self.base = Text("--", 40, 700, "text2")
        c1, c2 = QVBoxLayout(), QVBoxLayout()
        c1.addWidget(self.latest)
        c1.addWidget(Text("Latest boot", 15, 400, "muted"))
        c2.addWidget(self.base)
        c2.addWidget(Text("Recent typical", 15, 400, "muted"))
        nums.addLayout(c1)
        nums.addLayout(c2)
        rl.addLayout(nums)
        self.msg = Text("", 17, 400, "text2", wrap=True)
        rl.addWidget(self.msg)
        rl.addWidget(Text("CHANGES SINCE THE PREVIOUS BOOT", 14, 600, "muted"))
        self.changes = QPlainTextEdit()
        self.changes.setReadOnly(True)
        rl.addWidget(self.changes, 1)
        btn = ArrowButton("Open timeline")
        btn.clicked.connect(on_timeline)
        rl.addWidget(btn, alignment=Qt.AlignLeft)
        root.addWidget(left, 3)
        root.addWidget(right, 2)

    def refresh(self) -> None:
        self.load(lambda svc: svc.boot_analysis(90), self._render, None, "boot")

    def _render(self, a) -> None:
        self.msg.setText(a.message)
        if a.points:
            t0, t1 = a.points[0].when, a.points[-1].when
            span = max((t1 - t0).total_seconds(), 1)
            pts = [(((p.when - t0).total_seconds() / span), p.seconds) for p in a.points]
            labels = [fmt_local(t0 + (t1 - t0) * i / 4, "%d %b") for i in range(5)]
            self.chart.set_data(pts, [], labels, max(p.seconds for p in a.points) * 1.25, " s")
        else:
            self.chart.set_data([], [], [], 60, " s")
        self.latest.setText(f"{a.latest.seconds:.0f} s" if a.latest else "--")
        self.base.setText(f"{a.baseline_seconds:.0f} s" if a.baseline_seconds else "--")
        if a.latest is None:
            self.status.set("No data yet", "muted")
        elif a.slower:
            self.status.set("Slower than usual", "amber")
        else:
            self.status.set("Normal", "green")
        self.changes.setPlainText("\n".join(f"{fmt_local(c.occurred_at, '%m-%d %H:%M')}  [{c.severity.name}] {c.semantic_text}"
                                            for c in a.related_changes) or "None recorded.")
