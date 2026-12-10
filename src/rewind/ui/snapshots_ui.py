"""Snapshots (browse / compare / take) and Reports screens."""
from __future__ import annotations

import os
import subprocess
import sys

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QTabWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from rewind.core.clock import fmt_local
from rewind.core.constants import ENTITY_LABELS
from rewind.ui.controls import Btn
from rewind.ui.kit import Card, PrimaryButton, StatusLine, Text
from rewind.ui.parts import clear_layout, scroll_area
from rewind.ui.screens import Screen
from rewind.ui.tokens import u
from rewind.ui.widgets import fill_table, make_table

def _safe(fn, arg) -> None:
    try:
        fn(arg)
    except RuntimeError:  # widget destroyed by a theme rebuild while the query ran
        pass


STATUS_ROLE = {"complete": "green", "partial": "amber", "failed": "red", "running": "blue"}


class SnapshotsScreen(Screen):
    title = "Snapshots"

    def __init__(self, svc):
        super().__init__()
        self.svc = svc
        self._snaps: list[dict] = []
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(u(18))
        left = Card(28)
        ll = QVBoxLayout(left)
        ll.setContentsMargins(u(20), u(18), u(20), u(18))
        ll.setSpacing(u(10))
        head = QHBoxLayout()
        head.addWidget(Text("Saved states", 22, 700))
        self.count = Text("", 15, 700, "green")
        head.addWidget(self.count)
        head.addStretch()
        ll.addLayout(head)
        self.take_btn = PrimaryButton("Take snapshot now")
        self.take_btn.clicked.connect(self.take)
        ll.addWidget(self.take_btn)
        self.list = QListWidget()
        self.list.setSpacing(u(6))
        self.list.currentRowChanged.connect(self._pick)
        ll.addWidget(self.list, 1)

        right = Card(28)
        rl = QVBoxLayout(right)
        rl.setContentsMargins(u(10), u(6), u(10), u(10))
        self.tabs = QTabWidget()
        rl.addWidget(self.tabs)
        # overview
        ov = QWidget()
        ol = QVBoxLayout(ov)
        ol.setContentsMargins(u(20), u(16), u(20), u(16))
        self.o_title = Text("Select a snapshot", 24, 700)
        self.o_status = StatusLine("", "muted", 16, 600)
        self.o_note = Text("", 15, 400, "text2", wrap=True)
        self.collectors = make_table(["Collector", "Status", "Items", "ms", "Details"])
        ol.addWidget(self.o_title)
        ol.addWidget(self.o_status)
        ol.addWidget(self.o_note)
        ol.addWidget(self.collectors, 1)
        self.tabs.addTab(ov, "Overview")
        # state
        st = QWidget()
        sl = QVBoxLayout(st)
        sl.setContentsMargins(u(20), u(16), u(20), u(16))
        self.s_filter = QLineEdit()
        self.s_filter.setPlaceholderText("Filter this snapshot's contents…")
        self.s_filter.textChanged.connect(self._fill_state)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Item", "Details"])
        sl.addWidget(self.s_filter)
        sl.addWidget(self.tree, 1)
        self.tabs.addTab(st, "What the PC looked like")
        # compare
        cp = QWidget()
        cl = QVBoxLayout(cp)
        cl.setContentsMargins(u(20), u(16), u(20), u(16))
        bar = QHBoxLayout()
        bar.addWidget(Text("Compare with", 16, 500, "muted"))
        self.other = QComboBox()
        bar.addWidget(self.other, 1)
        go = Btn("Compare")
        go.clicked.connect(self._compare)
        bar.addWidget(go)
        cl.addLayout(bar)
        self.cmp_body = QWidget()
        self.cmp_l = QVBoxLayout(self.cmp_body)
        self.cmp_l.setContentsMargins(0, 0, u(6), 0)
        self.cmp_l.setSpacing(u(8))
        cl.addWidget(scroll_area(self.cmp_body), 1)
        self.tabs.addTab(cp, "Compare")
        root.addWidget(left, 3)
        root.addWidget(right, 7)
        self._state_cache: dict[str, list[dict]] = {}

    def refresh(self) -> None:
        self.load(lambda svc: svc.snapshots(300), self._render_list, None, "snapshots")

    def _render_list(self, snaps: list) -> None:
        cur = self.list.currentRow()
        self._snaps = snaps
        self.list.blockSignals(True)
        self.list.clear()
        for s in snaps:
            icon = {"complete": "●", "partial": "◐", "failed": "✕", "running": "…"}.get(s["status"], "•")
            QListWidgetItem(f"{icon}  #{s['id']}  {s['kind'].upper()}  ·  {s['status']}\n     {fmt_local(s['started_at'], '%Y-%m-%d  %H:%M:%S')}", self.list)
        self.list.blockSignals(False)
        self.count.setText(str(len(snaps)))
        self.other.clear()
        for s in snaps:
            self.other.addItem(f"#{s['id']}  {fmt_local(s['started_at'], '%m-%d %H:%M')}  ({s['kind']})", s["id"])
        if snaps:
            self.list.blockSignals(True)
            self.list.setCurrentRow(cur if 0 <= cur < len(snaps) else 0)
            self.list.blockSignals(False)
            self._pick(self.list.currentRow())
        else:
            self.o_title.setText("No snapshots yet")
            self.o_note.setText("Press “Take snapshot now”. The first snapshot is the baseline; later ones reveal what changed.")

    def _pick(self, row: int) -> None:
        if not 0 <= row < len(self._snaps):
            return
        sid = self._snaps[row]["id"]
        self._pick_gen = getattr(self, "_pick_gen", 0) + 1
        gen = self._pick_gen
        self.o_title.setText(f"Snapshot #{sid} - loading…")

        def fetch(svc):
            return svc.snapshot_detail(sid), svc.snapshot_state(sid)

        def render(res):
            if gen != self._pick_gen:
                return
            d, state = res
            self.o_title.setText(f"Snapshot #{sid} - {d['kind']} - {fmt_local(d['started_at'], '%Y-%m-%d %H:%M:%S')}")
            self.o_status.set(d["status"].capitalize(), STATUS_ROLE.get(d["status"], "muted"))
            notes = {"complete": "Every required collector succeeded.", "partial": "A required collector failed or was limited. Missing data is never treated as 'removed'.",
                     "failed": "No collector produced usable data."}
            self.o_note.setText(notes.get(d["status"], "") + (f"  Collected in {d['duration_ms']} ms." if d.get("duration_ms") else ""))
            fill_table(self.collectors, [[c["collector"], c["status"], c["item_count"], c["duration_ms"],
                                          "; ".join(f"{e['code']}: {e['message']}" for e in c["errors"]) or "; ".join(c["warnings"][:1])]
                                         for c in d["collectors"]])
            self._state_cache = state
            self._fill_state()

        from rewind.ui.aio import run_query

        run_query(fetch, lambda r: _safe(render, r), None, "snapshot_detail")

    def _fill_state(self) -> None:
        needle = self.s_filter.text().strip().lower()
        self.tree.clear()
        for etype, items in self._state_cache.items():
            sel = [i for i in items if not needle or needle in i["name"].lower()]
            if not sel:
                continue
            top = QTreeWidgetItem([f"{ENTITY_LABELS.get(etype, etype)}  ({len(sel)})", ""])
            self.tree.addTopLevelItem(top)
            for i in sel[:300]:
                a = i["attrs"]
                detail = ", ".join(f"{k}={v}" for k, v in list(a.items())[:3] if v not in (None, "", []))
                top.addChild(QTreeWidgetItem([i["name"], detail]))
            top.setExpanded(bool(needle))
        self.tree.resizeColumnToContents(0)

    def _compare(self) -> None:
        row = self.list.currentRow()
        if not 0 <= row < len(self._snaps) or self.other.currentData() is None:
            return
        a, b = self._snaps[row]["id"], int(self.other.currentData())
        clear_layout(self.cmp_l)
        if a == b:
            self.cmp_l.addWidget(Text("Choose a different snapshot to compare with.", 16, 500, "amber"))
            return
        self.cmp_l.addWidget(Text("Comparing…", 16, 500, "muted"))
        from rewind.ui.aio import run_query

        def render(cmp):
            clear_layout(self.cmp_l)
            r = cmp.result
            self.cmp_l.addWidget(Text(f"#{cmp.a['id']} ({fmt_local(cmp.a['started_at'])})  →  #{cmp.b['id']} ({fmt_local(cmp.b['started_at'])})", 17, 700))
            self.cmp_l.addWidget(Text("Only categories fully collected in both snapshots are compared.", 14, 400, "muted"))
            for t in sorted(set(r.counts_before) | set(r.counts_after)):
                self.cmp_l.addWidget(Text(f"{ENTITY_LABELS.get(t, t):<26} {r.counts_before.get(t, 0)}  →  {r.counts_after.get(t, 0)}", 15, 500))
            if not r.changes:
                self.cmp_l.addWidget(Text("No differences.", 16, 600, "green"))
            for title, kind, sym, role in (("NEW", "added", "+", "green"), ("MODIFIED", "modified", "~", "amber"), ("REMOVED", "removed", "-", "red")):
                items = [c for c in r.changes if c.change_type == kind]
                if items:
                    self.cmp_l.addWidget(Text(f"{title} ({len(items)})", 14, 700, role))
                    for c in items[:150]:
                        self.cmp_l.addWidget(Text(f"{sym}  {c.semantic_text}   [{c.severity.name}]", 15, 400, "text2", wrap=True))
            self.cmp_l.addStretch()

        def err(exc):
            clear_layout(self.cmp_l)
            self.cmp_l.addWidget(Text(f"Could not compare: {exc}", 16, 500, "red"))

        run_query(lambda svc: svc.compare_snapshots(a, b), lambda r: _safe(render, r), lambda e: _safe(err, e), "compare")

    def take(self) -> None:
        from rewind.ui.background import snapshot_in_background

        from rewind.ui.controls import toast

        self.take_btn.setText("Taking snapshot…")
        self.take_btn.set_busy(True)

        def done(out, err):
            self.take_btn.set_busy(False)
            self.take_btn.setText("Take snapshot now")
            if err:
                QMessageBox.warning(self, "Rewind", f"The snapshot failed: {err}")
            else:
                toast(f"Snapshot #{out.snapshot_id}: {out.status}, {len(out.changes)} change(s)", "ok")
            self.refresh()

        snapshot_in_background(self.svc, "full", done, self)


class ReportsScreen(Screen):
    title = "Reports"

    def __init__(self, svc, on_new):
        super().__init__()
        self.svc = svc
        self._rows: list[dict] = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        card = Card(28)
        cl = QVBoxLayout(card)
        cl.setContentsMargins(u(24), u(20), u(24), u(20))
        top = QHBoxLayout()
        top.addWidget(Text("Exported reports", 24, 700))
        top.addStretch()
        new = PrimaryButton("New report from an investigation")
        new.clicked.connect(on_new)
        top.addWidget(new)
        cl.addLayout(top)
        self.table = make_table(["Created", "Format", "File"])
        self.table.currentCellChanged.connect(lambda *_: self._sel())
        cl.addWidget(self.table, 1)
        row = QHBoxLayout()
        self.b_open, self.b_dir, self.b_del = Btn("Open"), Btn("Show in folder"), Btn("Remove from list")
        for b, f in ((self.b_open, self._open), (self.b_dir, self._folder), (self.b_del, self._delete)):
            b.clicked.connect(f)
            row.addWidget(b)
        row.addStretch()
        cl.addLayout(row)
        self.empty = Text("No reports yet. Run an investigation, then choose Export report.", 16, 400, "text2", wrap=True)
        cl.addWidget(self.empty)
        lay.addWidget(card)

    def refresh(self) -> None:
        def render(rows):
            self._rows = rows
            fill_table(self.table, [[fmt_local(r["created_at"], "%Y-%m-%d %H:%M"), r["format"].upper(), r["path"]] for r in rows])
            self.empty.setVisible(not rows)
            self._sel()

        self.load(lambda svc: svc.reports(), render, None, "reports")

    def _cur(self) -> dict | None:
        r = self.table.currentRow()
        return self._rows[r] if 0 <= r < len(self._rows) and self.table.item(r, 2) and self.table.item(r, 2).text() == self._rows[r]["path"] else None

    def _sel(self) -> None:
        cur = self._cur()
        exists = bool(cur) and os.path.exists(cur["path"])
        self.b_open.setEnabled(exists)
        self.b_dir.setEnabled(exists)
        self.b_del.setEnabled(bool(cur))

    def _open(self) -> None:
        cur = self._cur()
        if cur:
            QDesktopServices.openUrl(QUrl.fromLocalFile(cur["path"]))

    def _folder(self) -> None:
        cur = self._cur()
        if not cur:
            return
        if sys.platform == "win32":
            subprocess.Popen(["explorer", "/select,", os.path.normpath(cur["path"])], shell=False)
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(cur["path"])))

    def _delete(self) -> None:
        cur = self._cur()
        if cur and QMessageBox.question(self, "Remove", "Remove this report from the list? The file itself is not deleted.") == QMessageBox.Yes:
            from rewind.ui.aio import run_query

            run_query(lambda w: w.delete_report_record(cur["id"]), lambda _r: _safe(lambda _x: self.refresh(), 0), None, "delete_report")
