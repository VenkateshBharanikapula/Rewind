"""Master-detail browsers for Software, Services, Startup, Drivers and Network configuration."""
from __future__ import annotations

import csv
from datetime import timedelta

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QLineEdit, QMessageBox, QTabWidget, QVBoxLayout, QWidget

from rewind.core.clock import fmt_local, utcnow
from rewind.ui.controls import Btn
from rewind.ui.aio import run_query
from rewind.ui.controls import toast
from rewind.ui.kit import Card, PrimaryButton, StatusLine, Text
from rewind.ui.lists import DictTableModel, make_table_view
from rewind.ui.parts import RangeTabs, clear_layout, scroll_area
from rewind.ui.states import ViewState
from rewind.ui.screens import Screen
from rewind.ui.tokens import u


class EntityBrowser(Screen):
    """Table on the left (virtualised, instant search/sort), rich detail on the right (history loads asynchronously)."""

    def __init__(self, svc, etype: str, noun: str, columns: list[tuple[str, str]], open_timeline,
                 extra_filters: list[tuple[str, str]] | None = None, title: str = ""):
        super().__init__()
        self.svc, self.etype, self.noun, self.columns, self.open_timeline = svc, etype, noun, columns, open_timeline
        self.title = title or noun.title() + "s"
        self.extra_filters = dict(extra_filters or [])
        self._detail_gen = 0
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(u(18))
        left = Card(28)
        ll = QVBoxLayout(left)
        ll.setContentsMargins(u(22), u(18), u(22), u(18))
        ll.setSpacing(u(12))
        bar = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText(f"Search {noun}s…")
        self.search.setClearButtonEnabled(True)
        self._debounce = QTimer(self, singleShot=True, interval=120)
        self._debounce.timeout.connect(self._apply_search)
        self.search.textChanged.connect(lambda _t: self._debounce.start())
        bar.addWidget(self.search, 1)
        self.btn_export = Btn("Export CSV", "secondary", 15)
        self.btn_export.clicked.connect(self._export)
        bar.addWidget(self.btn_export)
        ll.addLayout(bar)
        opts = [("All", "all"), ("Changed in 7 days", "changed"), ("Added in 7 days", "added"), ("Removed", "removed")]
        opts += [(lab, key) for key, lab in self.extra_filters.items()]
        self.filters = RangeTabs(opts, 0, size=14)
        self.filters.changed.connect(lambda _k: self.refresh())
        ll.addWidget(self.filters)
        self.count = Text("", 14, 500, "muted")
        ll.addWidget(self.count)
        cols = [(lambda r: r["name"], "Name")]
        for attr, head in columns:
            cols.append(((lambda r, a=attr: self.fmt(r["attrs"].get(a))), head))
        cols += [(lambda r: fmt_local(r["first_seen"], "%Y-%m-%d"), "First seen"), (lambda r: r.get("_status", ""), "Status")]
        self.model = DictTableModel(cols)
        self.view, self.proxy = make_table_view(self.model, [260] + [150] * len(columns) + [110, 100])
        self.view.selectionModel().currentRowChanged.connect(lambda *_: self._select())
        self.state = ViewState(self.view)
        ll.addWidget(self.state, 1)
        self.actions = QHBoxLayout()
        ll.addLayout(self.actions)
        right = Card(28)
        rl = QVBoxLayout(right)
        rl.setContentsMargins(u(24), u(20), u(24), u(20))
        rl.setSpacing(u(10))
        self.d_title = Text(f"Select a {noun}", 24, 700, wrap=True)
        self.d_status = StatusLine("", "muted", 16, 600)
        rl.addWidget(self.d_title)
        rl.addWidget(self.d_status)
        self.d_body = QWidget()
        self.d_l = QVBoxLayout(self.d_body)
        self.d_l.setContentsMargins(0, 0, u(6), 0)
        self.d_l.setSpacing(u(8))
        rl.addWidget(scroll_area(self.d_body), 1)
        self.btn_tl = PrimaryButton("Show in timeline")
        self.btn_tl.clicked.connect(self._to_timeline)
        self.btn_tl.setEnabled(False)
        rl.addWidget(self.btn_tl)
        root.addWidget(left, 3)
        root.addWidget(right, 2)
        self.build_actions()

    def build_actions(self) -> None:
        """Subclasses add action buttons here."""

    def refresh(self) -> None:
        mode, etype = self.filters.current(), self.etype

        def fetch(svc):
            week = utcnow() - timedelta(days=7)
            rows = svc.entities(etype, mode == "removed")
            if mode == "removed":
                rows = [r for r in rows if r["removed_at"]]
            elif mode == "changed":
                keys = svc.repo.recent_changed_keys(etype, week)
                rows = [r for r in rows if r["key"] in keys]
            elif mode == "added":
                keys = svc.repo.recent_changed_keys(etype, week, "added")
                rows = [r for r in rows if r["key"] in keys]
            elif mode in self.extra_filters:
                rows = [r for r in rows if self.match_extra(mode, r)]
            for r in rows:
                r["_status"] = "removed" if r["removed_at"] else self.status_of(r)
            return rows, bool(svc.snapshots(1))

        def render(res):
            rows, has_snap = res
            self.model.set_rows(rows)
            self._apply_search()
            if not rows:
                self.state.show_empty(f"No {self.noun}s to show", "Nothing has been recorded yet. Take a snapshot from the Home screen."
                                      if not has_snap else "No items match this filter.")
            else:
                self.state.show_content()
            self._select()

        self.load(fetch, render, self.state, f"{self.etype}_list")

    def _apply_search(self) -> None:
        self.proxy.setFilterFixedString(self.search.text().strip())
        self.count.setText(f"{self.proxy.rowCount()} of {self.model.rowCount()} {self.noun}(s)")

    def match_extra(self, key: str, row: dict) -> bool:
        return True

    def status_of(self, row: dict) -> str:
        return "present"

    @staticmethod
    def fmt(v) -> str:
        return ", ".join(map(str, v)) if isinstance(v, list) else ("" if v is None else str(v))

    def selected(self) -> dict | None:
        idx = self.view.currentIndex()
        if not idx.isValid():
            return None
        return self.model.rows[self.proxy.mapToSource(idx).row()]

    def _select(self) -> None:
        e = self.selected()
        self._detail_gen += 1
        clear_layout(self.d_l)
        if not e:
            self.d_title.setText(f"Select a {self.noun}")
            self.d_status.set("", "muted")
            self.d_l.addWidget(Text(f"Pick a {self.noun} on the left to see its details, history and related changes.", 16, 400, "text2", wrap=True))
            self.btn_tl.setEnabled(False)
            self.update_actions(None)
            return
        self.btn_tl.setEnabled(True)
        self.d_title.setText(e["name"])
        self.d_status.set("Removed " + fmt_local(e["removed_at"], "%Y-%m-%d") if e["removed_at"] else "Present", "red" if e["removed_at"] else "green")
        self.d_l.addWidget(Text("DETAILS", 13, 700, "muted"))
        for k, v in e["attrs"].items():
            if v in (None, "", []):
                continue
            row = QHBoxLayout()
            row.addWidget(Text(k.replace("_", " ").title(), 15, 400, "text2"))
            row.addStretch()
            val = Text(self.fmt(v), 15, 600, wrap=True)
            val.setMaximumWidth(u(420))
            row.addWidget(val)
            holder = QWidget()
            holder.setLayout(row)
            self.d_l.addWidget(holder)
        hist = Text("Loading history…", 14, 500, "muted")
        self.d_l.addWidget(hist)
        self.d_l.addStretch()
        self.update_actions(e)
        gen, etype, key = self._detail_gen, self.etype, e["key"]

        def fetch(svc):
            h = svc.entity_history(etype, key)
            around = []
            if h["changes"]:
                around = [c for c in svc.related_changes(h["changes"][-1].occurred_at, 30) if c.entity_key != key][:8]
            return h, around

        def render(res):
            if gen != self._detail_gen:
                return
            h, around = res
            idx = self.d_l.indexOf(hist)
            hist.deleteLater()
            parts = [Text(f"HISTORY  ({len(h['changes'])} change(s), first seen {fmt_local(e['first_seen'], '%Y-%m-%d')})", 13, 700, "muted")]
            if not h["changes"]:
                parts.append(Text("No changes recorded since Rewind first saw it.", 15, 400, "text2", wrap=True))
            for c in h["changes"][-12:][::-1]:
                parts.append(Text(f"{fmt_local(c.occurred_at, '%Y-%m-%d %H:%M')}   [{c.severity.name}]", 14, 700))
                parts.append(Text(c.semantic_text, 15, 400, "text2", wrap=True))
            if around:
                parts.append(Text("ALSO CHANGED NEAR THE LAST CHANGE (±30 MIN)", 13, 700, "muted"))
                parts += [Text(f"{fmt_local(c.occurred_at, '%H:%M')}  {c.semantic_text}", 14, 400, "text2", wrap=True) for c in around]
            for i, w in enumerate(parts):
                self.d_l.insertWidget(idx + i, w)

        run_query(fetch, lambda r: _safe_call(render, r), None, f"{etype}_history")

    def update_actions(self, e: dict | None) -> None:
        """Subclasses enable/disable their buttons."""

    def _to_timeline(self) -> None:
        e = self.selected()
        if e:
            self.open_timeline(e["name"])

    def _export(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Export list", f"rewind-{self.etype}.csv", "*.csv")
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow([self.model.headerData(c, Qt.Horizontal) for c in range(self.model.columnCount())])
                for r in range(self.proxy.rowCount()):
                    w.writerow([self.proxy.index(r, c).data() or "" for c in range(self.model.columnCount())])
            toast(f"Saved {self.proxy.rowCount()} rows to {path}", "ok", 4000)
        except OSError as exc:
            QMessageBox.warning(self, "Rewind", f"Could not save: {exc}")


def _safe_call(fn, arg) -> None:
    try:
        fn(arg)
    except RuntimeError:  # widget destroyed by a theme rebuild while the query ran
        pass


class ServicesBrowser(EntityBrowser):
    def __init__(self, svc, open_timeline):
        super().__init__(svc, "service", "service", [("start_type", "Startup"), ("executable", "Program")], open_timeline,
                         [("auto", "Auto-start"), ("disabled", "Disabled")])

    def match_extra(self, key, row):
        st = row["attrs"].get("start_type")
        return st == ("automatic" if key == "auto" else "disabled")


class SoftwareBrowser(EntityBrowser):
    def __init__(self, svc, open_timeline):
        super().__init__(svc, "application", "application", [("version", "Version"), ("publisher", "Publisher")], open_timeline,
                         title="Software")


class DriversBrowser(EntityBrowser):
    def __init__(self, svc, open_timeline):
        super().__init__(svc, "driver", "driver", [("version", "Version"), ("provider", "Provider"), ("device_class", "Class")], open_timeline,
                         [("unsigned", "Unsigned")])

    def match_extra(self, key, row):
        return row["attrs"].get("signed") is False


class StartupBrowser(EntityBrowser):
    """Startup entries with explicit, confirmed, reversible enable/disable."""

    def __init__(self, svc, open_timeline):
        super().__init__(svc, "startup", "startup entry", [("location", "Where"), ("state", "State"), ("executable", "Program")],
                         open_timeline, [("disabled", "Disabled")], title="Startup")

    def match_extra(self, key, row):
        return row["attrs"].get("state") == "disabled"

    def build_actions(self) -> None:
        self.btn_dis, self.btn_en, self.btn_undo = Btn("Disable…"), Btn("Enable…"), Btn("Undo last action")
        for b, f in ((self.btn_dis, lambda: self._toggle(False)), (self.btn_en, lambda: self._toggle(True)), (self.btn_undo, self._undo)):
            b.clicked.connect(f)
            self.actions.addWidget(b)
        self.actions.addStretch()
        self.actions.addWidget(Text("Nothing is deleted; every change can be undone.", 13, 400, "muted"))
        self.update_actions(None)

    def update_actions(self, e) -> None:
        state = e["attrs"].get("state") if e else None
        self.btn_dis.setEnabled(bool(e) and state != "disabled" and not e["removed_at"])
        self.btn_en.setEnabled(bool(e) and state == "disabled")
        self.btn_undo.setEnabled(any(a["status"] == "applied" for a in self.svc.actions(5)))

    def _toggle(self, enable: bool) -> None:
        e = self.selected()
        if not e:
            return
        try:
            plan = self.svc.plan_startup(e["key"], enable)
        except Exception as exc:
            QMessageBox.warning(self, "Rewind", str(exc))
            return
        box = QMessageBox(self)
        box.setWindowTitle("Confirm change")
        box.setText(("Enable" if enable else "Disable") + f" “{plan.display_name}” at startup?")
        box.setInformativeText("\n".join(plan.summary) + (f"\n\nNot possible: {plan.blocked_reason}" if plan.blocked_reason else ""))
        if plan.blocked_reason:
            box.setStandardButtons(QMessageBox.Ok)
            box.exec()
            return
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.Cancel)
        box.setDefaultButton(QMessageBox.Cancel)
        if box.exec() == QMessageBox.Yes:
            self._busy(True)

            def done_ok(aid):
                self._busy(False)
                toast(f"Done - you can undo this any time (action #{aid})", "ok", 3800)
                self.refresh()

            def done_err(exc):
                self._busy(False)
                QMessageBox.warning(self, "Rewind", f"The change could not be applied: {exc}")

            # registry write + the follow-up snapshot run on a worker thread with its own connection
            run_query(lambda w: w.apply_startup(plan), lambda r: _safe_call(done_ok, r), lambda e: _safe_call(done_err, e), "apply_startup")

    def _busy(self, on: bool) -> None:
        for b in (self.btn_dis, self.btn_en, self.btn_undo):
            b.setEnabled(not on)

    def _undo(self) -> None:
        last = next((a for a in self.svc.actions(10) if a["status"] == "applied"), None)
        if not last or QMessageBox.question(self, "Undo", f"Undo “{last['kind'].replace('_', ' ')}” for {last['display_name']}?") != QMessageBox.Yes:
            return
        self._busy(True)

        def done(_r):
            self._busy(False)
            toast("Undone", "ok")
            self.refresh()

        def err(exc):
            self._busy(False)
            QMessageBox.warning(self, "Rewind", str(exc))

        run_query(lambda w: w.undo_action(last["id"]), lambda r: _safe_call(done, r), lambda e: _safe_call(err, e), "undo_startup")


class NetworkConfigScreen(Screen):
    title = "Network Configuration"

    def __init__(self, svc, open_timeline):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.tabs = QTabWidget()
        self.cfg = EntityBrowser(svc, "network_config", "network setting", [("dns_servers", "DNS"), ("gateway", "Gateway"), ("ip_address", "IP")],
                                 open_timeline, title="Network settings")
        self.adp = EntityBrowser(svc, "network_adapter", "adapter", [("status", "Status"), ("mac", "MAC"), ("vpn_like", "VPN-like")],
                                 open_timeline, title="Adapters")
        self.tabs.addTab(self.cfg, "IP · DNS · Proxy")
        self.tabs.addTab(self.adp, "Adapters")
        lay.addWidget(self.tabs)

    def refresh(self) -> None:
        self.cfg.refresh()
        self.adp.refresh()
