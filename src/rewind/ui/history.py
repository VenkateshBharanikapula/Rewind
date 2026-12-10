"""History hub, What Changed, Timeline and Search screens."""
from __future__ import annotations

from datetime import datetime, timedelta

from PySide6.QtCore import QDateTime, QTimer, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QPlainTextEdit, QDateTimeEdit, QFrame, QGridLayout, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from rewind.core.clock import ensure_utc, fmt_local, utcnow
from rewind.core.constants import Severity
from rewind.core.timeparse import parse_since
from rewind.search.engine import SearchHit
from rewind.ui.controls import Btn
from rewind.ui.navmap import HUB_ITEMS
from rewind.ui.aio import run_query
from rewind.ui.controls import Btn, PrimaryButton, toast
from rewind.ui.kit import Card, Chevron, Text
from rewind.ui.lists import ChangeList
from rewind.ui.parts import CATEGORY_GROUPS
from rewind.ui.states import ViewState
from rewind.ui.parts import ActivityStrip, ChipBar, EmptyState, RangeTabs, Section, StatCard, clear_layout, scroll_area
from rewind.ui.screens import Screen, explain
from rewind.ui.tokens import u


# --------------------------------------------------------------------- hub

class HubCard(Card):
    def __init__(self, key: str, title: str, desc: str, nav):
        super().__init__(26, clickable=True)
        self.key = key
        self.clicked.connect(lambda: nav(key))
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(f"{title}. {desc}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(u(24), u(20), u(24), u(18))
        lay.setSpacing(u(2))
        top = QHBoxLayout()
        top.addWidget(Text(title, 22, 700))
        top.addStretch()
        top.addWidget(Chevron("right", 24))
        lay.addLayout(top)
        self.value = Text("--", 40, 700, "green")
        lay.addWidget(self.value)
        self.caption = Text("", 14, 500, "muted")
        lay.addWidget(self.caption)
        lay.addSpacing(u(6))
        lay.addWidget(Text(desc, 15, 400, "text2", wrap=True))
        lay.addStretch()
        self._nav = nav

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self._nav(self.key)
        else:
            super().keyPressEvent(e)


class HistoryHub(Screen):
    title = "History"

    def __init__(self, svc, nav):
        super().__init__()
        self.svc = svc
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(u(16))
        lay.addWidget(Text("Everything Rewind remembers about this PC. Start with What Changed, or open any tool below.", 17, 400, "text2", wrap=True))
        inner = QWidget()
        grid = QGridLayout(inner)
        grid.setContentsMargins(0, 0, u(8), 0)
        grid.setSpacing(u(18))
        self.cards: dict[str, HubCard] = {}
        for i, (k, t, d) in enumerate(HUB_ITEMS):
            c = HubCard(k, t, d, nav)
            self.cards[k] = c
            grid.addWidget(c, i // 3, i % 3)
        for col in range(3):
            grid.setColumnStretch(col, 1)
        lay.addWidget(scroll_area(inner), 1)

    def refresh(self) -> None:
        def render(stats):
            for k, c in self.cards.items():
                v, cap = stats.get(k, ("--", ""))
                c.value.setText(v)
                c.caption.setText(cap)

        self.load(lambda svc: svc.hub_stats(), render, None, "hub")

# ------------------------------------------------------------ shared detail

DAY_RANGES = [("Today", "today"), ("Yesterday", "yesterday"), ("3 days", "3d"), ("7 days", "7d"), ("30 days", "30d")]
CAT_LABELS = [g for g, _ in CATEGORY_GROUPS]
CAT_OF = {et: g for g, ets in CATEGORY_GROUPS for et in ets}


def entry_group(e) -> str:
    return CAT_OF.get(e.category, "Events")


def _safe(fn, arg) -> None:
    try:
        fn(arg)
    except RuntimeError:  # widget destroyed by a theme rebuild while the query ran
        pass


class ChangeDetail(Card):
    """Right-hand pane: everything about the selected entry, plus actions. Related changes load asynchronously."""

    def __init__(self, screen: Screen, on_investigate, on_timeline=None):
        super().__init__(28)
        self.on_investigate, self.on_timeline = on_investigate, on_timeline
        self._entry = None
        self._gen = 0
        lay = QVBoxLayout(self)
        lay.setContentsMargins(u(24), u(20), u(24), u(20))
        lay.setSpacing(u(8))
        self.title = Text("Select a change", 22, 700, wrap=True)
        self.meta = Text("Pick an item on the left to see exactly what changed, why it was rated this way, and what else changed nearby.",
                         15, 400, "text2", wrap=True)
        lay.addWidget(self.title)
        lay.addWidget(self.meta)
        self.body = QPlainTextEdit()
        self.body.setReadOnly(True)
        lay.addWidget(self.body, 1)
        row = QHBoxLayout()
        self.b_inv = PrimaryButton("Investigate from here")
        self.b_inv.clicked.connect(lambda: self._entry and self.on_investigate(self._entry.ts))
        self.b_copy = Btn("Copy", "secondary", 15)
        self.b_copy.clicked.connect(self._copy)
        row.addWidget(self.b_inv)
        row.addWidget(self.b_copy)
        self.b_tl = None
        if on_timeline:
            self.b_tl = Btn("Show in timeline", "ghost", 15)
            self.b_tl.clicked.connect(lambda: self._entry and self.on_timeline(self._entry.ts))
            row.addWidget(self.b_tl)
        row.addStretch()
        lay.addLayout(row)
        self._enable(False)

    def _enable(self, on: bool) -> None:
        for b in (self.b_inv, self.b_copy, self.b_tl):
            if b is not None:
                b.setEnabled(on)

    def show_entry(self, e) -> None:
        self._entry = e
        self._gen += 1
        if e is None:
            self.title.setText("Select a change")
            self.meta.setText("Pick an item on the left to see exactly what changed, why it was rated this way, and what else changed nearby.")
            self.body.clear()
            self._enable(False)
            return
        self._enable(e.kind != "event")
        self.b_copy.setEnabled(True)
        self.title.setText(e.title)
        self.meta.setText(f"{fmt_local(e.ts, '%A %d %B %Y, %H:%M:%S')}   ·   {e.severity.icon} {e.severity.name}")
        head = [e.detail, ""]
        for c in e.children:
            head += ["WHY THIS RATING", f"  {c.why}"] + [f"    +{pts:<3} {name}" for name, pts in c.factors] + [""]
        self.body.setPlainText("\n".join(head + ["OTHER CHANGES WITHIN 30 MINUTES", "  loading…"]))
        gen, ts, ids = self._gen, e.ts, {c.id for c in e.children}

        def fetch(svc):
            return [c for c in svc.related_changes(ts, 30) if c.id not in ids][:12]

        def render(rel):
            if gen != self._gen:
                return
            tail = ["OTHER CHANGES WITHIN 30 MINUTES"] + ([f"  {fmt_local(c.occurred_at, '%H:%M')}  [{c.severity.name}] {c.semantic_text}" for c in rel] or ["  none"])
            self.body.setPlainText("\n".join(head + tail))

        run_query(fetch, lambda r: _safe(render, r), None, "related")

    def _copy(self) -> None:
        if self._entry:
            e = self._entry
            QGuiApplication.clipboard().setText(f"{fmt_local(e.ts, '%Y-%m-%d %H:%M')}  [{e.severity.name}] {e.title}\n{e.detail}")
            toast("Copied to the clipboard", "ok")


# ------------------------------------------------------------ What Changed

class WhatChangedScreen(Screen):
    title = "What Changed"

    def __init__(self, svc, on_investigate, on_timeline, on_snapshot, on_timeline_at=None):
        super().__init__()
        self.svc, self.on_investigate, self.on_snapshot = svc, on_investigate, on_snapshot
        self._sev_filter: set[str] = set()
        self._entries: list = []
        self._reviewed = 0
        self._has_snapshots = True
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(u(14))
        row1 = QHBoxLayout()
        row1.setSpacing(u(12))
        row1.addWidget(Text("Since", 17, 500, "muted"))
        self.tabs = RangeTabs(DAY_RANGES, 3)
        self.tabs.changed.connect(lambda _k: self.refresh())
        row1.addWidget(self.tabs, 1)
        self.btn_reviewed = Btn("Mark all as reviewed", "secondary", 15, icon="check")
        self.btn_reviewed.clicked.connect(self._reviewed_all)
        self.btn_copy = Btn("Copy summary", "ghost", 15)
        self.btn_copy.clicked.connect(self._copy)
        for b in (self.btn_reviewed, self.btn_copy):
            row1.addWidget(b)
        lay.addLayout(row1)
        stats = QHBoxLayout()
        stats.setSpacing(u(14))
        self.stat: dict[str, StatCard] = {}
        for name, role in (("CRITICAL", "red"), ("HIGH", "red"), ("MEDIUM", "amber"), ("LOW", "blue"), ("INFO", "muted")):
            c = StatCard(name, name.title(), role)
            c.clicked_key.connect(self._toggle_sev)
            self.stat[name] = c
            stats.addWidget(c)
            explain(c, f"{name}: click to show only {name.lower()} changes. Click again to clear.")
        lay.addLayout(stats)
        self.chips = ChipBar(CAT_LABELS)
        self.chips.changed.connect(self._render)
        lay.addWidget(self.chips)
        split = QHBoxLayout()
        split.setSpacing(u(18))
        self.list = ChangeList(show_date=True)
        self.state = ViewState(self.list)
        self.detail = ChangeDetail(self, on_investigate, on_timeline_at)
        self.list.selected.connect(self.detail.show_entry)
        split.addWidget(self.state, 3)
        split.addWidget(self.detail, 2)
        lay.addLayout(split, 1)

    def refresh(self) -> None:
        rng = self.tabs.current()

        def fetch(svc):
            return svc.timeline(rng, min_severity=Severity.INFO), svc.reviewed_up_to(), bool(svc.snapshots(1))

        def render(res):
            self._entries, self._reviewed, self._has_snapshots = res
            self._render()

        self.load(fetch, render, self.state, "what_changed")

    def _toggle_sev(self, key: str) -> None:
        self._sev_filter = set() if self._sev_filter == {key} else {key}
        self._render()

    def _visible(self) -> list:
        cats = self.chips.selected()
        return [e for e in self._entries if (not cats or entry_group(e) in cats) and (not self._sev_filter or e.severity.name in self._sev_filter)]

    def _render(self) -> None:
        counts = {s.name: 0 for s in Severity}
        for e in self._entries:
            counts[e.severity.name] += 1
        for k, c in self.stat.items():
            c.set(counts[k])
        if not self._has_snapshots:
            self.state.show_empty("No history yet", "Rewind has not recorded anything. Take a snapshot to create your baseline; after that every change "
                                  "is detected and listed here.", "Take a snapshot now", self.on_snapshot)
            return
        shown = self._visible()
        if not shown:
            self.state.show_empty("All quiet", "No changes match your filters." if (self._sev_filter or self.chips.selected()) else
                                  "Nothing changed in this period. Rewind keeps watching and will list new changes here.")
            return
        self.state.show_content()
        rows: list[tuple] = []
        for title, pred, role in (("NEEDS ATTENTION", lambda e: e.severity >= Severity.HIGH, "red"),
                                  ("WORTH A LOOK", lambda e: e.severity == Severity.MEDIUM, "amber"),
                                  ("MINOR CHANGES", lambda e: e.severity < Severity.MEDIUM, "muted")):
            items = sorted((e for e in shown if pred(e)), key=lambda x: x.ts, reverse=True)
            if items:
                rows.append(("header", title, role, len(items)))
                rows += [("entry", e, any((c.id or 0) > self._reviewed for c in e.children)) for e in items]
        self.list.set_rows(rows)
        self.btn_reviewed.setEnabled(any(r[0] == "entry" and r[2] for r in rows))

    def _reviewed_all(self) -> None:
        self._reviewed = 10**12
        self._render()
        run_query(lambda w: w.mark_reviewed(), lambda _r: None, None, "mark_reviewed")

    def _copy(self) -> None:
        lines = [f"Rewind - what changed ({self.tabs.current()})"]
        for e in sorted(self._visible(), key=lambda x: x.ts, reverse=True):
            lines.append(f"{fmt_local(e.ts, '%Y-%m-%d %H:%M')}  [{e.severity.name}] {e.title}: {e.detail.splitlines()[0] if e.detail else ''}")
        QGuiApplication.clipboard().setText("\n".join(lines))
        toast("Summary copied to the clipboard", "ok")


# ---------------------------------------------------------------- Timeline

RANGE_OPTS = [("1 hour", "1h"), ("6 hours", "6h"), ("24 hours", "24h"), ("7 days", "7d"), ("30 days", "30d"), ("Custom", "custom")]
SEV_OPTS = [("All", "0"), ("Low+", "1"), ("Medium+", "2"), ("High+", "3")]


class TimelineScreen(Screen):
    title = "Timeline"

    def __init__(self, svc, on_investigate):
        super().__init__()
        self.svc, self.on_investigate = svc, on_investigate
        self._entries: list = []
        self._reviewed = 0
        self._start = self._end = None
        self._pending_jump = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(u(12))
        r1 = QHBoxLayout()
        r1.setSpacing(u(12))
        self.range = RangeTabs(RANGE_OPTS, 3, size=15)
        self.range.changed.connect(self._range_changed)
        r1.addWidget(self.range, 1)
        self.sev = RangeTabs(SEV_OPTS, 0, size=15)
        self.sev.changed.connect(lambda _k: self.refresh())
        r1.addWidget(self.sev)
        lay.addLayout(r1)
        self.custom = QWidget()
        cl = QHBoxLayout(self.custom)
        cl.setContentsMargins(0, 0, 0, 0)
        now = QDateTime.currentDateTime()
        self.d_from, self.d_to = QDateTimeEdit(now.addDays(-2)), QDateTimeEdit(now)
        for d in (self.d_from, self.d_to):
            d.setCalendarPopup(True)
            d.setDisplayFormat("yyyy-MM-dd HH:mm")
            d.dateTimeChanged.connect(lambda *_: self.refresh())
        cl.addWidget(Text("From", 15, 500, "muted"))
        cl.addWidget(self.d_from)
        cl.addWidget(Text("to", 15, 500, "muted"))
        cl.addWidget(self.d_to)
        cl.addStretch()
        self.custom.hide()
        lay.addWidget(self.custom)
        r2 = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Filter the timeline (name, text)…")
        self.search.setClearButtonEnabled(True)
        self._debounce = QTimer(self, singleShot=True, interval=300)
        self._debounce.timeout.connect(self.refresh)
        self.search.textChanged.connect(lambda _t: self._debounce.start())
        r2.addWidget(self.search, 1)
        self.count = Text("", 14, 600, "muted")
        r2.addWidget(self.count)
        lay.addLayout(r2)
        self.chips = ChipBar(CAT_LABELS)
        self.chips.changed.connect(self._render)
        lay.addWidget(self.chips)
        self.strip = ActivityStrip()
        self.strip.jump.connect(self._jump)
        sc = Card(22)
        sl = QVBoxLayout(sc)
        sl.setContentsMargins(u(16), u(10), u(16), u(8))
        sl.addWidget(self.strip)
        lay.addWidget(sc)
        split = QHBoxLayout()
        split.setSpacing(u(18))
        self.list = ChangeList(show_date=False)
        self.state = ViewState(self.list)
        self.detail = ChangeDetail(self, on_investigate)
        self.list.selected.connect(self.detail.show_entry)
        split.addWidget(self.state, 3)
        split.addWidget(self.detail, 2)
        lay.addLayout(split, 1)

    def set_search(self, text: str) -> None:
        self.search.setText(text)

    def show_at(self, ts: datetime) -> None:
        age = utcnow() - ensure_utc(ts)
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self.chips.clear()
        self.sev.set_current("0")
        key = "24h" if age < timedelta(hours=24) else "7d" if age < timedelta(days=7) else "30d"
        if age >= timedelta(days=30):
            key = "custom"
            self.d_from.setDateTime(QDateTime.fromSecsSinceEpoch(int((ensure_utc(ts) - timedelta(days=1)).timestamp())))
            self.d_to.setDateTime(QDateTime.fromSecsSinceEpoch(int((ensure_utc(ts) + timedelta(days=1)).timestamp())))
        self.range.set_current(key)
        self.custom.setVisible(key == "custom")
        self._pending_jump = ts
        self.refresh()

    def _range_changed(self, key: str) -> None:
        self.custom.setVisible(key == "custom")
        self.refresh()

    def _bounds(self) -> tuple[datetime, datetime]:
        key = self.range.current()
        if key == "custom":
            return ensure_utc(self.d_from.dateTime().toPython()), ensure_utc(self.d_to.dateTime().toPython())
        return parse_since(key), utcnow() + timedelta(minutes=1)

    def refresh(self) -> None:
        start, end = self._bounds()
        sev, text = Severity(int(self.sev.current())), self.search.text().strip() or None
        self._start, self._end = start, end

        def fetch(svc):
            return svc.timeline(start, end, sev, None, text), svc.reviewed_up_to(), bool(svc.snapshots(1))

        def render(res):
            self._entries, self._reviewed, has = res
            if not has:
                self.state.show_empty("Nothing recorded yet", "Take a snapshot from the Home screen. The timeline fills in as Rewind notices changes.")
                return
            self._render()

        self.load(fetch, render, self.state, "timeline")

    def _render(self) -> None:
        cats = self.chips.selected()
        entries = [e for e in self._entries if not cats or CAT_OF.get(e.category, "Events") in cats]
        self.strip.set_data(entries, self._start, self._end)
        self.count.setText(f"{len(entries)} event(s)")
        if not entries:
            self.state.show_empty("No events in this view", "Try a wider time range, a lower severity, or clear the filters.")
            return
        self.state.show_content()
        rows, day, per_day = [], None, {}
        for e in entries:
            per_day[fmt_local(e.ts, "%A, %d %B %Y")] = per_day.get(fmt_local(e.ts, "%A, %d %B %Y"), 0) + 1
        for e in sorted(entries, key=lambda x: x.ts, reverse=True):
            d = fmt_local(e.ts, "%A, %d %B %Y")
            if d != day:
                day = d
                rows.append(("header", d.upper(), "muted", per_day[d]))
            rows.append(("entry", e, any((c.id or 0) > self._reviewed for c in e.children)))
        self.list.set_rows(rows)
        if self._pending_jump is not None:
            ts, self._pending_jump = self._pending_jump, None
            self.list.jump_to(ts)

    def _jump(self, ts: datetime) -> None:
        self.list.jump_to(ensure_utc(ts))


# ------------------------------------------------------------------ Search

class SearchScreen(Screen):
    title = "Search"
    back_to = "home"

    def __init__(self, svc, open_hit):
        super().__init__()
        self.svc, self.open_hit = svc, open_hit
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(u(14))
        from rewind.ui.controls import SearchField

        self.box = SearchField("Search changes, applications, services, drivers, events or a date (2026-08-16, August 16)…", "", 760)
        self.box.setMinimumWidth(u(420))
        self.box.setMaximumWidth(16777215)
        self.box.set_provider(lambda svc, q: svc.search(q))
        self.box.submitted.connect(self.run)
        self.box.chosen.connect(open_hit)
        lay.addWidget(self.box)
        self.summary = Text("", 16, 500, "muted")
        lay.addWidget(self.summary)
        self.body = QWidget()
        self.body_l = QVBoxLayout(self.body)
        self.body_l.setContentsMargins(0, 0, u(8), 0)
        self.body_l.setSpacing(u(10))
        lay.addWidget(scroll_area(self.body), 1)
        self.hits: list[SearchHit] = []

    def run(self, query: str) -> None:
        query = query.strip()
        self.box.set_text(query)
        if not query:
            clear_layout(self.body_l)
            self.summary.setText("Type something to search.")
            return
        self.summary.setText(f"Searching for “{query}”…")
        self.load(lambda svc: svc.search(query), lambda hits: self._show(query, hits), None, "search")

    def _show(self, query: str, hits: list) -> None:
        clear_layout(self.body_l)
        self.hits = hits
        self.summary.setText(f"{len(hits)} result(s) for “{query}”" if hits else f"No results for “{query}”.")
        if not hits:
            self.body_l.addWidget(EmptyState("Nothing found", "Try a shorter word, an application name, a driver name, or a date such as 2026-08-16.", role="muted"))
            return
        groups: dict[str, list[SearchHit]] = {}
        for h in hits:
            groups.setdefault(h.kind, []).append(h)
        for kind, items in groups.items():
            sec = Section(kind.replace("_", " ").upper(), len(items), expanded=True)
            for h in items[:60]:
                sec.add(self._row(h))
            self.body_l.addWidget(sec)
        self.body_l.addStretch()

    def _row(self, h: SearchHit) -> QFrame:
        card = Card(20, clickable=True)
        card.setFocusPolicy(Qt.StrongFocus)
        card.clicked.connect(lambda: self.open_hit(h))
        lay = QHBoxLayout(card)
        lay.setContentsMargins(u(20), u(12), u(20), u(12))
        col = QVBoxLayout()
        col.setSpacing(0)
        col.addWidget(Text(h.title, 16, 600, wrap=True))
        col.addWidget(Text(" · ".join(x for x in (h.when, h.detail) if x), 14, 400, "muted"))
        lay.addLayout(col, 1)
        lay.addWidget(Chevron("right", 22))
        return card
