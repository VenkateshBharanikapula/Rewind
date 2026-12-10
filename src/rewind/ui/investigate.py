"""Guided investigation: choose a problem, choose when, read ranked suspects with plain-language reasons."""
from __future__ import annotations

from datetime import timedelta

from PySide6.QtCore import QDateTime, QTime, Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDateTimeEdit,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSlider,
    QStackedWidget,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from rewind.core.clock import ensure_utc, fmt_local, parse_iso, utcnow
from rewind.core.constants import CORRELATION_DISCLAIMER, ENTITY_LABELS
from rewind.correlation.engine import PROBLEM_KINDS, ProblemSpec
from rewind.incidents.investigation import compare_times, observe_behaviour
from rewind.ui import tokens as tk
from rewind.ui.controls import Btn
from rewind.ui.kit import Card, Chevron, Gauge, LineChart, PrimaryButton, Text
from rewind.ui.parts import EmptyState, RangeTabs, clear_layout, scroll_area
from rewind.ui.screens import Screen
from rewind.ui.tokens import C, u
from rewind.ui.widgets import fill_table, make_table

PROBLEM_TEXT = {
    "slow_pc": "Everything feels sluggish or laggy.",
    "slow_boot": "Windows takes longer to start and be usable.",
    "network": "The internet or network is slow or keeps dropping.",
    "crash": "Apps or Windows crash, freeze or restart.",
    "storage": "Free disk space dropped unexpectedly.",
    "other": "It just feels different and I'm not sure why.",
}
METRIC_CHOICES = [("CPU usage", "cpu_usage_pct", "%"), ("Memory in use", "mem_used_pct", "%"), ("Boot duration", "boot_duration_s", " s")]


def _safe(fn, arg) -> None:
    try:
        fn(arg)
    except RuntimeError:  # widget destroyed by a theme rebuild while the query ran
        pass


class ChoiceCard(Card):
    def __init__(self, key: str, title: str, text: str):
        super().__init__(22, clickable=True)
        self.key, self.selected = key, False
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(f"{title}. {text}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(u(20), u(16), u(20), u(16))
        lay.setSpacing(u(4))
        lay.addWidget(Text(title, 19, 700))
        lay.addWidget(Text(text, 15, 400, "text2", wrap=True))

    def set_selected(self, on: bool) -> None:
        self.selected = on
        self.update()

    def paintEvent(self, ev):
        super().paintEvent(ev)
        if self.selected:
            from PySide6.QtGui import QPainter, QPen

            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(QPen(C(tk.T.accent), 2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), u(22), u(22))

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.clicked.emit()
        else:
            super().keyPressEvent(e)


class SuspectCard(Card):
    def __init__(self, f: dict, rank: int, on_timeline):
        super().__init__(22)
        self.f = f
        lay = QVBoxLayout(self)
        lay.setContentsMargins(u(20), u(14), u(20), u(14))
        lay.setSpacing(u(8))
        head = QHBoxLayout()
        head.setSpacing(u(16))
        g = Gauge(78, 7, unit="", suffix="", big=20, small=1)
        g.set(f["score"] / 100, str(f["score"]))
        head.addWidget(g)
        col = QVBoxLayout()
        col.setSpacing(u(2))
        col.addWidget(Text(f"#{rank}  {f['title']}", 17, 700, wrap=True))
        role = "red" if f["score"] >= 70 else "amber" if f["score"] >= 45 else "muted"
        meta = f"{f['classification']}   ·   {fmt_local(f['occurred_at'], '%H:%M:%S')}"
        if f.get("group_title"):
            meta += f"   ·   {f['group_title']}"
        col.addWidget(Text(meta, 14, 600, role, wrap=True))
        head.addLayout(col, 1)
        self.chev = Chevron("right", 22)
        head.addWidget(self.chev)
        lay.addLayout(head)
        self.more = QWidget()
        ml = QVBoxLayout(self.more)
        ml.setContentsMargins(u(94), 0, 0, 0)
        ml.setSpacing(u(4))
        ml.addWidget(Text("WHY THIS SCORE", 12, 700, "muted"))
        for r in f["reasons"]:
            if r["points"]:
                ml.addWidget(Text(f"+{r['points']:<3} {r['label']} - {r['explanation']}", 14, 400, "text2", wrap=True))
        ml.addWidget(Text(CORRELATION_DISCLAIMER, 13, 400, "muted", wrap=True))
        b = Btn("Show in timeline")
        b.clicked.connect(lambda: on_timeline(parse_iso(f["occurred_at"])))
        ml.addWidget(b, alignment=Qt.AlignLeft)
        lay.addWidget(self.more)
        self.more.hide()
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)

    def toggle(self) -> None:
        on = not self.more.isVisible()
        self.more.setVisible(on)
        self.chev.set_direction("down" if on else "right")

    def mouseReleaseEvent(self, e):
        if not isinstance(self.childAt(e.position().toPoint()), QPushButton):
            self.toggle()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.toggle()
        else:
            super().keyPressEvent(e)


class InvestigateScreen(Screen):
    title = "Investigate"
    back_to = "home"

    def __init__(self, svc, on_timeline_at=None):
        super().__init__()
        self.svc, self.on_timeline_at = svc, on_timeline_at or (lambda ts: None)
        self.current: dict | None = None
        self._ids: list[int] = []
        self._kind = "slow_pc"
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(u(18))

        left = Card(28)
        ll = QVBoxLayout(left)
        ll.setContentsMargins(u(20), u(18), u(20), u(18))
        ll.setSpacing(u(10))
        head = QHBoxLayout()
        head.addWidget(Text("My Investigations", 21, 700))
        self.count = Text("0", 15, 700, "green")
        head.addWidget(self.count)
        head.addStretch()
        ll.addLayout(head)
        new = PrimaryButton("+ New investigation")
        new.clicked.connect(self.show_form)
        ll.addWidget(new)
        self.list = QListWidget()
        self.list.setSpacing(u(6))
        self.list.currentRowChanged.connect(self._pick)
        ll.addWidget(self.list, 1)
        self.empty_note = Text("Nothing here yet. Start your first investigation with the button above.", 14, 400, "muted", wrap=True)
        ll.addWidget(self.empty_note)

        right = Card(28)
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        self.stack = QStackedWidget()
        rl.addWidget(self.stack)
        self._build_form()
        self._build_results()
        root.addWidget(left, 3)
        root.addWidget(right, 9)

    # ---------------------------------------------------------------- form
    def _build_form(self) -> None:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(u(28), u(24), u(28), u(24))
        lay.setSpacing(u(14))
        lay.addWidget(Text("What feels different?", 28, 700))
        lay.addWidget(Text("Rewind compares your PC before and after the moment you noticed, and ranks the changes that line up with it. "
                           "It shows correlation, never proof of cause.", 16, 400, "text2", wrap=True))
        grid = QGridLayout()
        grid.setSpacing(u(14))
        self.cards: dict[str, ChoiceCard] = {}
        for i, (k, label) in enumerate(PROBLEM_KINDS.items()):
            c = ChoiceCard(k, label, PROBLEM_TEXT[k])
            c.clicked.connect(lambda key=k: self._choose(key))
            self.cards[k] = c
            grid.addWidget(c, i // 3, i % 3)
        lay.addLayout(grid)
        lay.addWidget(Text("When did you first notice it?", 18, 700))
        self.quick = RangeTabs([("Just now", "0"), ("1 hour ago", "60"), ("3 hours ago", "180"), ("This morning", "morning"), ("Yesterday", "yesterday")], 1, size=14)
        self.quick.changed.connect(self._quick)
        lay.addWidget(self.quick)
        row = QHBoxLayout()
        self.when = QDateTimeEdit(QDateTime.currentDateTime().addSecs(-3600))
        self.when.setCalendarPopup(True)
        self.when.setDisplayFormat("yyyy-MM-dd HH:mm")
        row.addWidget(Text("Exact time", 15, 500, "muted"))
        row.addWidget(self.when)
        row.addSpacing(u(24))
        row.addWidget(Text("Look back", 15, 500, "muted"))
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(30, 720)
        self.slider.setSingleStep(15)
        self.slider.setPageStep(60)
        self.slider.setValue(120)
        self.slider.setFixedWidth(u(300))
        self.slider.setAccessibleName("Look-back window in minutes")
        self.look_lbl = Text("2 h", 16, 700)
        self.slider.valueChanged.connect(lambda v: self.look_lbl.setText(f"{v // 60} h {v % 60:02d} min" if v % 60 else f"{v // 60} h"))
        row.addWidget(self.slider)
        row.addWidget(self.look_lbl)
        row.addStretch()
        lay.addLayout(row)
        self.go = PrimaryButton("Find related changes")
        self.go.clicked.connect(self.run)
        lay.addWidget(self.go, alignment=Qt.AlignLeft)
        self.form_msg = Text("", 15, 500, "amber", wrap=True)
        lay.addWidget(self.form_msg)
        lay.addStretch()
        self.stack.addWidget(page)
        self._choose("slow_pc")

    def _choose(self, key: str) -> None:
        self._kind = key
        for k, c in self.cards.items():
            c.set_selected(k == key)

    def _quick(self, key: str) -> None:
        now = QDateTime.currentDateTime()
        if key.isdigit():
            self.when.setDateTime(now.addSecs(-int(key) * 60))
        elif key == "morning":
            self.when.setDateTime(QDateTime(now.date(), QTime(9, 0)))
        elif key == "yesterday":
            self.when.setDateTime(QDateTime(now.date().addDays(-1), QTime(12, 0)))

    def prefill(self, ts) -> None:
        local = ts.astimezone()
        self.when.setDateTime(QDateTime(local.year, local.month, local.day, local.hour, local.minute))
        self.show_form()

    def show_form(self) -> None:
        self.list.blockSignals(True)
        self.list.setCurrentRow(-1)
        self.list.blockSignals(False)
        self.stack.setCurrentIndex(0)

    # ------------------------------------------------------------- results
    def _build_results(self) -> None:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(u(24), u(20), u(24), u(16))
        lay.setSpacing(u(12))
        top = QHBoxLayout()
        top.setSpacing(u(18))
        self.top_gauge = Gauge(110, 9, unit="strongest", suffix="", big=26, small=11)
        top.addWidget(self.top_gauge)
        col = QVBoxLayout()
        self.r_title = Text("", 22, 700, wrap=True)
        self.r_sub = Text("", 15, 500, "muted")
        self.r_headline = Text("", 16, 400, "text2", wrap=True)
        col.addWidget(self.r_title)
        col.addWidget(self.r_sub)
        col.addWidget(self.r_headline)
        top.addLayout(col, 1)
        lay.addLayout(top)
        self.tabs = QTabWidget()
        self.sus_body = QWidget()
        self.sus_l = QVBoxLayout(self.sus_body)
        self.sus_l.setContentsMargins(0, u(8), u(8), 0)
        self.sus_l.setSpacing(u(10))
        self.tabs.addTab(scroll_area(self.sus_body), "Suspects")
        chart = QWidget()
        cl = QVBoxLayout(chart)
        cl.setContentsMargins(u(8), u(10), u(8), u(8))
        bar = QHBoxLayout()
        bar.addWidget(Text("Metric", 15, 500, "muted"))
        self.metric_combo = QComboBox()
        for name, key, unit in METRIC_CHOICES:
            self.metric_combo.addItem(name, (key, unit))
        self.metric_combo.currentIndexChanged.connect(self._chart)
        bar.addWidget(self.metric_combo)
        bar.addStretch()
        bar.addWidget(Text("Vertical lines = recorded changes (blue low, amber medium, red high correlation)", 13, 400, "muted"))
        cl.addLayout(bar)
        self.line = LineChart()
        cl.addWidget(self.line, 1)
        self.tabs.addTab(chart, "Chart")
        ba = QWidget()
        bl = QHBoxLayout(ba)
        bl.setContentsMargins(u(8), u(10), u(8), u(8))
        self.cmp_table = make_table(["", "BEFORE", "AFTER"])
        self.cmp_text = QPlainTextEdit()
        self.cmp_text.setReadOnly(True)
        bl.addWidget(self.cmp_table, 2)
        bl.addWidget(self.cmp_text, 3)
        self.tabs.addTab(ba, "Before / After")
        self.obs = QPlainTextEdit()
        self.obs.setReadOnly(True)
        self.tabs.addTab(self.obs, "Behaviour")
        lay.addWidget(self.tabs, 1)
        row = QHBoxLayout()
        again = Btn("New investigation")
        again.clicked.connect(self.show_form)
        self.fmt = QComboBox()
        self.fmt.addItems(["html", "pdf", "json", "csv"])
        exp = PrimaryButton("Export report")
        exp.clicked.connect(self.export)
        dele = Btn("Delete")
        dele.clicked.connect(self.delete)
        row.addWidget(again)
        row.addStretch()
        row.addWidget(Text("Format", 14, 500, "muted"))
        row.addWidget(self.fmt)
        row.addWidget(exp)
        row.addWidget(dele)
        lay.addLayout(row)
        self.stack.addWidget(page)

    # --------------------------------------------------------------- logic
    def refresh(self) -> None:
        def render(rows):
            self._ids = [r["id"] for r in rows]
            self.list.blockSignals(True)
            self.list.clear()
            for r in rows:
                QListWidgetItem(f"{PROBLEM_KINDS.get(r['problem'], r['problem'])}\n{fmt_local(r['problem_time'], '%m/%d/%Y  %H:%M')}", self.list)
            self.list.blockSignals(False)
            self.count.setText(str(len(rows)))
            self.empty_note.setVisible(not rows)
            if self.current and self.current["id"] in self._ids:
                self.list.blockSignals(True)
                self.list.setCurrentRow(self._ids.index(self.current["id"]))
                self.list.blockSignals(False)

        self.load(lambda svc: svc.repo.list_investigations(100), render, None, "investigations")

    def run(self) -> None:
        when = ensure_utc(self.when.dateTime().toPython())
        kind, look = self._kind, self.slider.value()
        self.form_msg.setText("")
        self.go.setText("Analysing…")
        self.go.set_busy(True)

        def fetch(svc):
            if not svc.snapshots(1):
                return None
            return svc.investigate(kind, when, look).id          # runs and SAVES on a worker thread

        def done(iid):
            self.go.set_busy(False)
            self.go.setText("Find related changes")
            if iid is None:
                self.form_msg.setText("There is no history to compare yet. Take a snapshot first (Home → Take your first snapshot).")
                return
            self.refresh()
            self.show_saved(iid)

        def err(exc):
            self.go.set_busy(False)
            self.go.setText("Find related changes")
            self.form_msg.setText(f"The investigation failed: {exc}")

        from rewind.ui.aio import run_query

        run_query(fetch, lambda r: _safe(done, r), lambda e: _safe(err, e), "investigate")

    def _pick(self, row: int) -> None:
        if 0 <= row < len(self._ids):
            self.show_saved(self._ids[row])

    def show_saved(self, iid: int) -> None:
        def fetch(svc):
            d = svc.repo.get_investigation(iid)
            if not d:
                return None
            ba = compare_times(svc.repo, parse_iso(d["before_ts"]), parse_iso(d["after_ts"]))
            spec = ProblemSpec(d["problem"], parse_iso(d["problem_time"]), d["lookback_min"])
            obs = observe_behaviour(svc.repo, spec, utcnow())
            t = parse_iso(d["problem_time"])
            start, end = t - timedelta(minutes=d["lookback_min"]), min(t + timedelta(minutes=60), utcnow())
            series = {key: svc.repo.metric_series(key, start, end) for _n, key, _u in METRIC_CHOICES}
            return d, ba, obs, series, start, end

        def render(res):
            if res is None:
                return
            d, ba, obs, series, start, end = res
            self.current, self._series, self._window = d, series, (start, end)
            self.stack.setCurrentIndex(1)
            fs = d["findings"]
            self.r_title.setText(PROBLEM_KINDS.get(d["problem"], d["problem"]))
            self.r_sub.setText(f"around {fmt_local(d['problem_time'], '%Y-%m-%d %H:%M')}  ·  looked back {d['lookback_min']} min  ·  {len(fs)} change(s) considered")
            self.r_headline.setText(d["summary"] or "")
            top = fs[0]["score"] if fs else 0
            self.top_gauge.set(top / 100, str(top) if fs else "--")
            clear_layout(self.sus_l)
            if not fs:
                self.sus_l.addWidget(EmptyState("No changes found around that time", "Rewind recorded nothing in this window. Try a longer look-back, or check "
                                                "that monitoring was running (Home → Start monitoring).", role="muted"))
            for i, f in enumerate(fs[:25], 1):
                self.sus_l.addWidget(SuspectCard(f, i, self.on_timeline_at))
            self.sus_l.addStretch()
            self._chart()
            fill_table(self.cmp_table, [[ENTITY_LABELS.get(t, t), ba.counts_before.get(t, 0), ba.counts_after.get(t, 0)] for t in sorted(set(ba.counts_before) | set(ba.counts_after))])
            lines = []
            for title, kind, sym in (("NEW", "added", "+"), ("MODIFIED", "modified", "~"), ("REMOVED", "removed", "-")):
                items = [c for c in ba.changes if c.change_type == kind]
                if items:
                    lines += [title] + [f"  {sym} {c.semantic_text}" for c in items] + [""]
            self.cmp_text.setPlainText("\n".join(lines) or "No differences between the two points in time.")
            self.obs.setPlainText("\n".join(["OBSERVED BEHAVIOUR"] + [f"  - {o}" for o in obs or ["No relevant metric changes were recorded."]] + ["", CORRELATION_DISCLAIMER]))

        from rewind.ui.aio import run_query

        run_query(fetch, lambda r: _safe(render, r), None, "investigation_detail")

    def _chart(self) -> None:
        d = getattr(self, "current", None)
        if not d or not getattr(self, "_series", None):
            return
        key, unit = self.metric_combo.currentData()
        start, end = self._window
        series = self._series.get(key, [])
        span = max((end - start).total_seconds(), 1)
        marks = []
        for f in d["findings"]:
            x = (parse_iso(f["occurred_at"]) - start).total_seconds() / span
            if 0 <= x <= 1:
                marks.append((x, "red" if f["score"] >= 70 else "amber" if f["score"] >= 45 else "blue"))
        labels = [fmt_local(start + (end - start) * i / 5, "%H:%M") for i in range(6)]
        self.line.set_data([((ts - start).total_seconds() / span, v) for ts, v in series], marks, labels, max([v for _, v in series] + [1]) * 1.2, unit)

    def export(self) -> None:
        d = self.current
        if not d:
            return
        fmt = self.fmt.currentText()
        path, _ = QFileDialog.getSaveFileName(self, "Save report", f"rewind-report.{fmt}", f"*.{fmt}")
        if not path:
            return
        from rewind.ui.aio import run_query
        from rewind.ui.controls import toast

        def fetch(svc):
            from rewind.incidents.investigation import run_investigation

            res = run_investigation(svc.repo, ProblemSpec(d["problem"], parse_iso(d["problem_time"]), d["lookback_min"]), utcnow())
            res.id = d["id"]
            return str(svc.export_report(res, fmt, path))       # report generation (incl. PDF) runs off the GUI thread

        toast("Generating report…", "info", 1500)
        run_query(fetch, lambda p: _safe(lambda x: toast(f"Report saved to {x}", "ok", 4200), p),
                  lambda e: _safe(lambda x: QMessageBox.warning(self, "Rewind", f"Could not save report: {x}"), e), "export_report")

    def delete(self) -> None:
        d = self.current
        if d and QMessageBox.question(self, "Delete investigation", "Delete this saved investigation? Rewind's history is not affected.") == QMessageBox.Yes:
            self.svc.delete_investigation(d["id"])
            self.current = None
            self.refresh()
            self.show_form()

    def restyle(self) -> None:
        super().restyle()
        self.quick.restyle()
